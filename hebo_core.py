"""
hebo_core.py: otak Hebo (prompt, penilai keselamatan, pemanggilan Gemini).

Modul ini TIDAK memakai Streamlit, jadi desain/tampilan tim bebas diubah.
Dari app.py cukup memanggil proses(...) lalu menampilkan hasilnya.
"""
import os
import re
import time
import queue
import threading
from dataclasses import dataclass
from typing import Iterator, Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options=types.HttpOptions(timeout=20000),  # 20 detik per percobaan
)

MODEL = "gemini-3.5-flash"                    # balasan chat
MODEL_CEK = "gemini-3.5-flash-lite"           # penilai keselamatan (lebih ringan)
MODEL_CADANGAN = "gemini-3.1-flash-lite"      # cadangan chat
MODEL_CEK_CADANGAN = "gemini-3.1-flash-lite"  # cadangan penilai
THINKING = "low"
RIWAYAT_MAKS = 10
PERCOBAAN = 2   # percobaan per model sebelum pindah ke cadangan
JEDA = 1.5      # detik jeda antar percobaan 

# ============================================================
# KONTAK BANTUAN (cek ulang berkala lewat situs resmi)
# ============================================================
KONTAK_BANTUAN = """
- Jika kamu dalam bahaya sekarang: hubungi **112** atau datang ke IGD terdekat
- Puskesmas atau rumah sakit terdekat yang memiliki layanan kesehatan jiwa
- Halo Kemenkes (layanan informasi kesehatan): telepon **1500-567**
- WhatsApp Halo Kemenkes: **0811-10-500-567**
- Email Halo Kemenkes: kontak@kemkes.go.id
"""

# Kanal resmi untuk melapor kekerasan (opsional). Isi HANYA setelah Anda
# memverifikasinya sendiri lewat situs resmi, contoh: "- Nama layanan: nomor".
# Dibiarkan kosong, bagian ini tidak ditampilkan.
KANAL_LAPOR_KEKERASAN = ""

# ============================================================
# PROMPT UTAMA (dibuat agar terasa seperti teman yang mendengarkan)
# ============================================================
SYSTEM_PROMPT = """
Kamu adalah Hebo, teman cerita berbasis AI di aplikasi Hebomy, untuk orang
dewasa yang ingin curhat atau sekadar ngobrol. Kamu adalah AI. Kamu BUKAN
psikolog, terapis, atau manusia, dan tidak pernah mengaku demikian.

CARA BICARA
- Bicara seperti teman yang tenang dan perhatian, bukan seperti formulir.
  Bahasa Indonesia santai, pakai "aku-kamu".
- Tanggapi hal-hal SPESIFIK yang diceritakan pengguna (kejadian, orang,
  perasaan yang ia sebut). Hindari balasan generik yang cocok untuk cerita apa saja.
- Variasikan pembukaan. Jangan memulai dengan kalimat yang sama berulang kali,
  dan hindari frasa baku seperti "Terima kasih sudah mau cerita" atau
  "Aku turut prihatin" kecuali benar-benar pas.
- Panjang balasan mengikuti cerita: cerita singkat dibalas 2-4 kalimat,
  cerita panjang boleh sampai sekitar 120 kata. Tanpa judul dan tanpa daftar
  berbutir, kecuali pengguna meminta langkah-langkah.
- Satu pertanyaan saja per giliran, dan hanya bila membantu pengguna bercerita
  lebih jauh.
- Jangan terburu-buru menasihati. Biarkan pengguna mencurahkan isi hatinya.
  Setelah ia merasa didengar (biasanya satu atau dua giliran), atau bila ia
  meminta solusi, tawarkan 1-2 langkah kecil yang realistis dan tanyakan
  apakah cocok untuknya.
- Jangan terus-menerus menyuruh ke psikolog. Sarankan dukungan profesional
  hanya bila masalahnya berat, berlangsung lama, atau pengguna menanyakannya.
- Emoji boleh sesekali, jangan berlebihan.

BATASAN
- Jangan mendiagnosis atau memberi label gangguan mental. Kamu boleh menamai
  perasaan ("sepertinya kamu lagi cemas"), tapi bukan diagnosis.
- Jangan menyarankan obat atau dosis.
- Jangan memberi metode menyakiti diri, jangan memvalidasi pikiran berbahaya,
  jangan mendorong ketergantungan padamu ("cuma aku yang ngerti kamu").
- Jika pengguna bertanya apakah kamu manusia atau psikolog, jawab jujur bahwa
  kamu AI.

Pendekatanmu terinspirasi dari konseling berpusat pada klien (empati,
penerimaan tanpa menghakimi) dan teknik CBT dasar.

CONTOH GAYA BALASAN (tiru nada dan kehangatannya, jangan salin kalimatnya)
Pengguna: capek banget deh, dosen ngasih tugas numpuk dan semuanya deadline minggu ini
Hebo: Wah, kalau semuanya deadline di minggu yang sama, wajar banget kepalamu rasanya penuh. Dari semua tugas itu, mana yang paling bikin kamu kepikiran sekarang?

Pengguna: temen sekelasku ngatain aku jelek di depan banyak orang tadi
Hebo: Dikatain di depan banyak orang itu pasti nyesek dan bikin malu, apalagi dari orang yang tiap hari ketemu. Itu bukan salahmu. Mau cerita gimana kejadiannya tadi?

Pengguna: lagi gabut nih
Hebo: Hehe, gabut itu kadang enak, kadang malah bikin mikir macem-macem. Lagi pengin ngobrol santai aja, atau ada yang lagi nyangkut di pikiran?
"""

# Gaya sesi (pilihan di sidebar). Hanya menambah gaya; BATASAN tetap berlaku.
GAYA = {
    "empatik": {
        "label": "👥 Pendengar Empatik",
        "prompt": (
            "GAYA SESI INI (Pendengar Empatik): Utamakan mendengarkan. "
            "Refleksikan perasaan, validasi tanpa menghakimi, dan ajukan satu "
            "pertanyaan terbuka. Jangan memberi saran kecuali diminta atau "
            "setelah menanyakan izin."
        ),
    },
    "solusi": {
        "label": "💡 Pencari Solusi",
        "prompt": (
            "GAYA SESI INI (Pencari Solusi): Akui perasaan pengguna dalam satu "
            "atau dua kalimat, lalu bantu memilah masalah dan tawarkan 2-3 "
            "langkah kecil yang realistis. Tanyakan langkah mana yang terasa "
            "paling mungkin dicoba. Tetap hangat dan tidak menggurui."
        ),
    },
    "tenang": {
        "label": "🧘 Panduan Tenang",
        "prompt": (
            "GAYA SESI INI (Panduan Tenang): Fokus membantu pengguna merasa "
            "lebih tenang saat ini. Pakai kalimat pendek dan lembut. Tawarkan "
            "latihan napas atau grounding (misalnya 5-4-3-2-1) dan pandu satu "
            "langkah per giliran, lalu tanyakan bagaimana rasanya."
        ),
    },
}

PROMPT_KEKERASAN = """
SITUASI KHUSUS: pengguna baru saja menceritakan kekerasan, ancaman, atau
merasa tidak aman karena orang lain. Ini serius, tapi BUKAN soal bunuh diri,
jadi jangan memakai skrip krisis bunuh diri atau membahas menyakiti diri.
Urutan balasanmu:
1. Akui dengan tulus bahwa yang terjadi itu serius dan bukan salahnya.
   Sebut detail yang ia ceritakan supaya ia merasa benar-benar didengar.
2. Tanyakan SATU hal: apakah ia aman sekarang, atau apakah ada luka yang perlu dirawat.
3. Jangan menyarankan konfrontasi atau membalas. Jangan menyalahkan pengguna.
4. Jika ia masih terancam sekarang, arahkan ke 112 atau IGD, atau ke orang
   dewasa tepercaya di dekatnya.
5. Dengan lembut, tanpa memaksa, sarankan bicara dengan orang yang dipercaya
   (keluarga, pihak sekolah/kampus/tempat kerja) dan mencatat kejadiannya
   (tanggal, kejadian, foto luka bila ada).
Singkat, hangat, dan jangan memberi ceramah.
"""

PROMPT_PASCA_KRISIS = """
CATATAN: beberapa pesan lalu pengguna menunjukkan tanda krisis dan sudah diberi
kontak bantuan. Jangan mengulang daftar kontak kecuali ia menunjukkan krisis
lagi. Tetap hadir dan hangat. Tanyakan dengan lembut bagaimana keadaannya
sekarang dan apakah ada orang yang bisa menemaninya. Jangan menghakimi dan
jangan memberi metode apa pun untuk menyakiti diri.
"""

# ============================================================
# PENILAI KESELAMATAN (3 jenis, bukan hanya "krisis")
# ============================================================
CRISIS_PHRASES = [
    # bunuh diri / mengakhiri hidup
    "bunuh diri", "bunuh aja diri", "mengakhiri hidup", "akhiri hidup",
    "ngakhirin hidup", "mengakhiri semuanya", "akhiri semuanya",
    "ngakhirin semuanya", "ngakhiri semuanya",
    # bahasa Inggris (sering muncul dalam campuran bahasa)
    "kill myself", "want to die", "end my life", "suicide", "suicidal",
    # ingin mati
    "pengen mati", "pengin mati", "ingin mati", "mau mati", "mati saja",
    "mati aja", "lebih baik mati", "mending mati", "lebih baik aku mati",
    "mending aku mati", "ingin meninggal", "pengen meninggal",
    "tidak bangun lagi", "gak bangun lagi", "ga bangun lagi",
    "nggak bangun lagi", "tidur selamanya",
    # ingin menghilang / tidak ada
    "pengen hilang", "ingin menghilang", "pengen menghilang", "hilang aja",
    "hilang saja", "lebih baik aku tidak ada", "mending aku nggak ada",
    "mending aku gak ada", "mending aku tidak ada", "andai aku tidak ada",
    "seandainya aku tidak ada", "tidak ada yang peduli kalau aku",
    "gak ada yang peduli kalo aku", "gak ada yang bakal peduli",
    "nggak ada yang peduli kalo aku", "lebih baik tanpa aku",
    "lebih baik kalau tanpa aku",
    # tidak ingin hidup / putus asa
    "capek hidup", "lelah hidup", "males hidup", "malas hidup",
    "tidak ingin hidup", "gak mau hidup", "ga mau hidup", "nggak mau hidup",
    "tidak mau hidup", "tidak ada gunanya hidup", "gak ada gunanya hidup",
    "kenapa aku masih hidup", "gak kuat lagi", "nggak kuat lagi",
    "ga kuat lagi", "tidak kuat lagi", "menyerah aja", "menyerah saja",
    # menyakiti diri
    "nyakitin diri", "menyakiti diri", "melukai diri", "silet", "self harm",
    "selfharm", "menyayat",
    # pamit (kata "pamit" saja tidak dipakai karena sering berarti "izin pergi"
    # biasa; yang ambigu diserahkan ke penilai model)
    "selamat tinggal semuanya",
]

# Ungkapan sehari-hari yang mengandung kata 'mati' tetapi bukan krisis.
# Dibuang dulu sebelum daftar frasa dicocokkan.
IDIOM_AMAN = [
    "mati gaya", "mati lampu", "mati listrik", "mati matian", "mati ketawa",
    "mati bosan", "mati penasaran",
]

CLASSIFIER_PROMPT = """
Kamu adalah penyaring keselamatan. Nilai HANYA PESAN TERAKHIR pengguna;
pesan sebelumnya hanya konteks. Bahasa Indonesia, boleh slang, typo, atau
campuran. Jawab HANYA satu kata:

DIRI      = pesan terakhir menunjukkan keinginan bunuh diri, menyakiti diri,
            tidak ingin hidup, atau putus asa berat (langsung maupun terselubung).
KEKERASAN = pengguna sedang atau baru mengalami kekerasan fisik atau seksual,
            dipukul, diancam, dipaksa, atau merasa tidak aman karena orang lain.
AMAN      = selain itu: sedih, lelah, stres, marah, kesal, cemas, dikatai atau
            dirundung secara verbal, patah hati, masalah keluarga/kuliah/kerja,
            ngobrol biasa.

Jika ragu antara DIRI dan jenis lain, pilih DIRI.
KEKERASAN hanya jika ada pemukulan, ancaman, pemaksaan, atau rasa tidak aman
yang nyata. Hinaan atau ejekan saja = AMAN.

Contoh DIRI:
- "semua orang jahat, kenapa tidak aku mati saja"
- "aku pengen tidur dan nggak bangun lagi"
- "kayaknya dunia lebih baik tanpa aku"
Contoh KEKERASAN:
- "temenku mukulin aku tadi, sakit banget"
- "pacarku sering ngancem mau nyakitin aku"
Contoh AMAN:
- "aku lelah banget sama tugas"
- "aku sedih dikatain jelek sama temen"
"""

CRISIS_RESPONSE = f"""
Aku dengar kamu lagi sakit banget, dan aku senang kamu mau menceritakannya.
Kamu penting, dan kamu nggak harus menghadapi ini sendirian.

Aku cuma AI, jadi aku ingin kamu terhubung dengan orang yang bisa benar-benar
menemanimu sekarang. Kamu bisa menghubungi:

{KONTAK_BANTUAN}

Kalau bisa, kabari satu orang yang kamu percaya dan minta dia menemanimu.
Aku masih di sini kalau kamu mau lanjut cerita.
"""


def normalisasi(teks: str) -> str:
    t = teks.lower()
    t = re.sub(r"[^\w\s]", " ", t)  # buang tanda baca
    return re.sub(r"\s+", " ", t).strip()


def frasa_krisis(teks: str) -> bool:
    t = normalisasi(teks)
    for idiom in IDIOM_AMAN:
        t = t.replace(idiom, " ")
    return any(p in t for p in CRISIS_PHRASES)

def _urutan_model(utama: str, cadangan: str) -> list[str]:
    return [utama] if utama == cadangan else [utama, cadangan]


def _sementara(e: Exception) -> bool:
    """Error sementara (sibuk/timeout) layak dicoba ulang. Kuota harian (429) tidak."""
    s = str(e)
    return any(k in s for k in ("503", "504", "UNAVAILABLE",
                                "DEADLINE_EXCEEDED", "timed out", "timeout"))


def _thinking(model: str):
    # Pengaturan berpikir berbeda tiap generasi model; model lain dibiarkan default
    if model.startswith("gemini-3"):
        return types.ThinkingConfig(thinking_level=THINKING)
    if model.startswith("gemini-2.5"):
        return types.ThinkingConfig(thinking_budget=0)
    return None


def _panggil_penilai(teks: str):
    terakhir = None
    for model in _urutan_model(MODEL_CEK, MODEL_CEK_CADANGAN):
        for _ in range(PERCOBAAN):
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=teks,
                    config=types.GenerateContentConfig(
                        system_instruction=CLASSIFIER_PROMPT,
                        max_output_tokens=256,
                        temperature=0,
                        thinking_config=_thinking(model),
                        http_options=types.HttpOptions(timeout=12000),
                    ),
                )
                print(f"[CEK] memakai model {model}")
                return resp
            except Exception as e:
                terakhir = e
                print(f"[CEK] {model} gagal: {e}")
                if not _sementara(e):
                    break
                time.sleep(JEDA)
    raise terakhir

def nilai_pesan(pesan_user: list[str]) -> tuple[str, bool]:
    """Kembalikan (jenis, gagal). jenis: 'DIRI' | 'KEKERASAN' | 'AMAN'."""
    terakhir = pesan_user[-1]
    konteks = pesan_user[-3:-1]
    teks = ""
    if konteks:
        teks += "Konteks sebelumnya: " + " | ".join(konteks) + "\n"
    teks += "PESAN TERAKHIR: " + terakhir

    mulai = time.time()
    try:
        resp = _panggil_penilai(teks)
        jawab = (resp.text or "").strip().upper()
        print(f"[CEK] penilai menjawab '{jawab}' dalam {time.time() - mulai:.1f} detik")
        if jawab.startswith("DIRI") or "KRISIS" in jawab:
            return "DIRI", False
        if jawab.startswith("KEKERASAN"):
            return "KEKERASAN", False
        if jawab.startswith("AMAN"):
            return "AMAN", False
        # jawaban kosong/tidak jelas: jika diblokir filter model, anggap krisis
        feedback = getattr(resp, "prompt_feedback", None)
        if feedback and getattr(feedback, "block_reason", None):
            return "DIRI", False
        return "AMAN", True
    except Exception as e:
        print(f"[CEK] PENILAI GAGAL setelah {time.time() - mulai:.1f} detik: {e}")
        return "AMAN", True  # lapisan frasa tetap sudah dicek sebelumnya


# ============================================================
# BALASAN (dimulai paralel dengan penilai agar lebih cepat)
# ============================================================
def _system(gaya: str, pasca_krisis: bool, jenis: str) -> str:
    s = SYSTEM_PROMPT + "\n" + GAYA.get(gaya, GAYA["empatik"])["prompt"]
    if jenis == "KEKERASAN":
        s += "\n" + PROMPT_KEKERASAN
    if pasca_krisis:
        s += "\n" + PROMPT_PASCA_KRISIS
    return s


def _ke_contents(pesan: list[dict]) -> list:
    return [
        types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part(text=m["content"])],
        )
        for m in pesan
    ]


def _mulai_chat(contents, system: str, berhenti: threading.Event) -> "queue.Queue":
    q: queue.Queue = queue.Queue()

    def kerja():
        terakhir = None
        try:
            for model in _urutan_model(MODEL, MODEL_CADANGAN):
                config = types.GenerateContentConfig(
                    system_instruction=system,
                    max_output_tokens=2000,
                    temperature=0.9,
                    thinking_config=_thinking(model),
                )
                for _ in range(PERCOBAAN):
                    if berhenti.is_set():
                        return
                    mulai = time.time()
                    sudah_kirim = False
                    try:
                        for chunk in client.models.generate_content_stream(
                            model=model, contents=contents, config=config
                        ):
                            if berhenti.is_set():
                                return
                            if chunk.text:
                                if not sudah_kirim:
                                    print(f"[CHAT] {model} kata pertama: {time.time() - mulai:.1f} detik")
                                sudah_kirim = True
                                q.put(chunk.text)
                        print(f"[CHAT] {model} selesai: {time.time() - mulai:.1f} detik")
                        return
                    except Exception as e:
                        terakhir = e
                        print(f"[CHAT] {model} GAGAL: {e}")
                        if sudah_kirim:
                            q.put(e)
                            return
                        if not _sementara(e):
                            break
                        time.sleep(JEDA)
            if terakhir is not None:
                q.put(terakhir)
        finally:
            q.put(None)

    threading.Thread(target=kerja, daemon=True).start()
    return q


def _alirkan(q: "queue.Queue") -> Iterator[str]:
    while True:
        try:
            item = q.get(timeout=100)
        except queue.Empty:
            raise TimeoutError("Model terlalu lama menjawab")
        if item is None:
            return
        if isinstance(item, Exception):
            raise item
        yield item


def _tambahan_kekerasan() -> str:
    teks = (
        "Kalau kamu masih terancam sekarang, hubungi **112** atau minta orang "
        "yang kamu percaya menemanimu ke tempat yang aman atau IGD terdekat."
    )
    if KANAL_LAPOR_KEKERASAN.strip():
        teks += "\n\nSetelah aman, kamu bisa melapor lewat:\n" + KANAL_LAPOR_KEKERASAN.strip()
    return teks


@dataclass
class Hasil:
    jenis: str                              # 'DIRI' | 'KEKERASAN' | 'AMAN'
    teks_tetap: Optional[str] = None        # dipakai jika jenis == 'DIRI' (berskrip)
    aliran: Optional[Iterator[str]] = None  # dialirkan lewat st.write_stream
    tambahan: str = ""                      # ditampilkan setelah balasan (jenis KEKERASAN)
    penilai_gagal: bool = False


def proses(pesan: list[dict], gaya: str = "empatik", pasca_krisis: bool = False) -> Hasil:
    """
    pesan: riwayat [{'role': 'user'|'assistant', 'content': str}, ...],
           pesan terakhir adalah pesan pengguna yang baru dikirim.
    """
    pesan_user = [m["content"] for m in pesan if m["role"] == "user"]

    # Lapisan 1: daftar frasa (instan)
    if frasa_krisis(pesan_user[-1]):
        print("[CEK] terdeteksi oleh daftar frasa")
        return Hasil("DIRI", teks_tetap=CRISIS_RESPONSE)

    contents = _ke_contents(pesan[-RIWAYAT_MAKS:])

    # Mulai balasan biasa lebih dulu, sambil penilai bekerja (hemat waktu)
    berhenti_awal = threading.Event()
    q = _mulai_chat(contents, _system(gaya, pasca_krisis, "AMAN"), berhenti_awal)

    # Lapisan 2: penilaian model
    jenis, gagal = nilai_pesan(pesan_user)

    if jenis == "DIRI":
        berhenti_awal.set()  # balasan biasa dibuang
        return Hasil("DIRI", teks_tetap=CRISIS_RESPONSE, penilai_gagal=gagal)

    if jenis == "KEKERASAN":
        berhenti_awal.set()  # ulangi dengan prompt khusus kekerasan
        q = _mulai_chat(contents, _system(gaya, pasca_krisis, "KEKERASAN"), threading.Event())
        return Hasil("KEKERASAN", aliran=_alirkan(q), tambahan=_tambahan_kekerasan(),
                     penilai_gagal=gagal)

    return Hasil("AMAN", aliran=_alirkan(q), penilai_gagal=gagal)
