# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regresi jaringan: kunci layanan tidak boleh ikut ke asal lain saat dialihkan."""
import sys, threading, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mesin"))
import jaringan

KUNCI = "KUNCI-PALSU-UJI"
BEARER = "Bearer " + KUNCI


class AlihJaringan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.permintaan = []

        class Jawaban(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                cls.permintaan.append((self.server.server_port, self.path, self.headers.get("Authorization")))
                tujuan = cls.alih.get(self.path.split("?", 1)[0])
                if tujuan:
                    self.send_response(302)
                    self.send_header("Location", tujuan)
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"ok")

        cls.utama = ThreadingHTTPServer(("127.0.0.1", 0), Jawaban)
        cls.lain = ThreadingHTTPServer(("127.0.0.1", 0), Jawaban)
        cls.url = f"http://127.0.0.1:{cls.utama.server_port}"
        cls.url_lain = f"http://127.0.0.1:{cls.lain.server_port}"
        cls.alih = {"/sama": cls.url + "/akhir", "/port": cls.url_lain + "/akhir",
                    "/host": f"http://localhost:{cls.utama.server_port}/akhir",
                    "/rantai": cls.url + "/port"}
        cls.utas = [threading.Thread(target=s.serve_forever, daemon=True) for s in (cls.utama, cls.lain)]
        for t in cls.utas:
            t.start()

    @classmethod
    def tearDownClass(cls):
        for s in (cls.utama, cls.lain):
            s.shutdown()
            s.server_close()
        for t in cls.utas:
            t.join()

    def setUp(self):
        self.permintaan.clear()

    def buka(self, jalur):
        with patch.dict("os.environ", {"no_proxy": "127.0.0.1,localhost"}):
            with jaringan.buka(self.url + jalur, kepala={**jaringan.UA, "Authorization": BEARER}) as r:
                self.assertEqual(r.read(), b"ok")
        self.assertEqual(self.permintaan[0][2], BEARER)

    def test_asal_sama_tetap_memakai_kunci(self):
        self.buka("/sama")
        self.assertEqual(self.permintaan[-1][2], BEARER)

    def test_port_lain_tanpa_kunci(self):
        self.buka("/port")
        self.assertIsNone(self.permintaan[-1][2])

    def test_host_lain_tanpa_kunci(self):
        self.buka("/host")
        self.assertIsNone(self.permintaan[-1][2])

    def test_rantai_pengalihan_tidak_membawa_kunci_ke_asal_lain(self):
        self.buka("/rantai")
        self.assertEqual(self.permintaan[1][2], BEARER)
        self.assertIsNone(self.permintaan[-1][2])


class AlihProtokol(unittest.TestCase):
    def alih(self, awal, akhir):
        # Transport TLS tidak ditiru dengan sertifikat longgar. Jalankan pembuat
        # permintaan pengalihan asli yang juga dipakai peladen lokal di atas.
        req = urllib.request.Request(awal, headers={"Authorization": BEARER})
        return jaringan._urllib()[1]().redirect_request(req, None, 302, "Found", {}, akhir)

    def test_https_ke_http_tanpa_kunci(self):
        req = self.alih("https://api.openalex.org:443/a", "http://api.openalex.org:443/b")
        self.assertIsNone(req.get_header("Authorization"))

    def test_port_bawaan_dan_huruf_host_tetap_asal_sama(self):
        req = self.alih("https://API.OPENALEX.ORG/a", "https://api.openalex.org:443/b")
        self.assertEqual(req.get_header("Authorization"), BEARER)


class UnduhParalel(unittest.TestCase):
    def test_paralel_dan_urutan_gagal_terjaga(self):
        import threading, time

        aktif, maks_aktif = 0, 0
        kunci = threading.Lock()

        def palsu(s):
            nonlocal aktif, maks_aktif
            with kunci:
                aktif += 1
                maks_aktif = max(maks_aktif, aktif)
            time.sleep(0.08)
            with kunci:
                aktif -= 1
            if s in ("2", "4"):
                raise LookupError("tidak ada")

        mulai = time.monotonic()
        gagal = jaringan.unduh_kitab(["1", "2", "3", "4"], palsu, pekerja=4)
        durasi = time.monotonic() - mulai
        self.assertEqual(gagal, ["2", "4"])
        self.assertGreaterEqual(maks_aktif, 2)
        self.assertLess(durasi, 0.28)

    def test_nomor_ganda_dideduplikasi_tanpa_balapan(self):
        import threading, time

        terpanggil, sedang, bentrok = [], set(), False
        kunci = threading.Lock()

        def palsu(s):
            nonlocal bentrok
            k = str(s)
            with kunci:
                if k in sedang:
                    bentrok = True
                sedang.add(k)
                terpanggil.append(k)
            time.sleep(0.05)
            with kunci:
                sedang.discard(k)

        gagal = jaringan.unduh_kitab(["100", "100", "200", 100], palsu, pekerja=4)
        self.assertEqual(gagal, [])
        self.assertFalse(bentrok)
        self.assertEqual(sorted(terpanggil), ["100", "200"])


if __name__ == "__main__":
    unittest.main()
