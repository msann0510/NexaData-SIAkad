import os
import json
import random
import datetime
from decimal import Decimal
from collections import defaultdict
import pymysql
from pymongo import MongoClient, ASCENDING

MYSQL_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",
    "database": "nexadata_siakad",
    "cursorclass": pymysql.cursors.DictCursor,
}

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB_NAME = "nexadata_siakad_nosql"
TARGET_COLLECTION = "mahasiswa"
OUTPUT_JSON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hasil_json")
OUTPUT_JSON_FILE = os.path.join(OUTPUT_JSON_DIR, "mahasiswa_embedded.json")

BATCH_SIZE = 2000
FILL_EMPTY_WITH_DUMMY = False  # Murni migrasi dari MySQL nexadata_siakad (tanpa dummy tambahan)


def sanitize_for_mongo(val):
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, datetime.datetime):
        return val
    if isinstance(val, datetime.date):
        return val.isoformat()
    if isinstance(val, datetime.timedelta):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return val.decode("utf-8", errors="ignore")
    return val


def sanitize_for_json(val):
    if isinstance(val, (datetime.datetime, datetime.date)):
        return val.isoformat()
    return sanitize_for_mongo(val)


def load_grouped_by_nim(cur, table_name, sanitize_fn):
    """Ambil data tabel anak dan kelompokkan berdasarkan nim."""
    grouped = defaultdict(list)
    cur.execute(f"SELECT * FROM `{table_name}`")
    for row in cur.fetchall():
        nim = row.get("nim")
        if nim is None:
            continue
        clean = {k: sanitize_fn(v) for k, v in row.items() if k != "nim"}
        grouped[nim].append(clean)
    return grouped


def random_date_str(start_year=2025, end_year=2026):
    start = datetime.date(start_year, 1, 1)
    end = datetime.date(end_year, 12, 20)
    delta = (end - start).days
    return (start + datetime.timedelta(days=random.randint(0, delta))).isoformat()


def make_dummy_krs(idx, kelas_ids):
    return {
        "id_krs": f"KRS{idx:08d}",
        "id_kelas": random.choice(kelas_ids),
        "semester": random.randint(1, 8),
        "tanggal_krs": random_date_str(2025, 2026),
        "status_krs": random.choice(["Disetujui", "Menunggu", "Ditolak"]),
    }


def make_dummy_khs(idx):
    return {
        "id_khs": f"KHS{idx:08d}",
        "semester": random.randint(1, 8),
        "ips": round(random.uniform(2.50, 4.00), 2),
        "total_sks": random.randint(18, 24),
    }


def make_dummy_presensi(idx, kelas_ids):
    return {
        "id_presensi": f"PRS{idx:08d}",
        "id_kelas": random.choice(kelas_ids),
        "tanggal": random_date_str(2025, 2026),
        "pertemuan_ke": random.randint(1, 14),
        "status_hadir": random.choice(["Hadir", "Hadir", "Hadir", "Izin", "Sakit", "Alpa"]),
    }


def make_dummy_tanskrip(idx):
    return {
        "id_transkrip": f"TRS{idx:08d}",
        "ipk": round(random.uniform(2.60, 4.00), 2),
        "total_sks_lulus": random.randint(20, 144),
        "tanggal_cetak": random_date_str(2025, 2026),
    }


def main():
    random.seed(42)
    os.makedirs(OUTPUT_JSON_DIR, exist_ok=True)
    sql_conn = pymysql.connect(**MYSQL_CONFIG)
    mongo = MongoClient(MONGO_URI)
    mongo_db = mongo[MONGO_DB_NAME]

    print(f"Menggabungkan (embed) relasi mahasiswa ke 1 collection '{TARGET_COLLECTION}' di MongoDB '{MONGO_DB_NAME}'...")
    print(f"Mode dummy pelengkap: {'AKTIF' if FILL_EMPTY_WITH_DUMMY else 'NONAKTIF'}")
    print("(Database MySQL nexadata_siakad TIDAK diubah/dihapus.)\n")

    with sql_conn.cursor() as cur:
        # 1. Load fakultas -> dict by id_fakultas
        cur.execute("SELECT * FROM `fakultas`")
        fakultas_map = {}
        for row in cur.fetchall():
            fid = row.get("id_fakultas")
            fakultas_map[fid] = {k: sanitize_for_mongo(v) for k, v in row.items()}

        # 2. Load prodi -> dict by id_prodi, langsung embed fakultas di dalamnya
        cur.execute("SELECT * FROM `prodi`")
        prodi_map = {}
        for row in cur.fetchall():
            pid = row.get("id_prodi")
            fid = row.get("id_fakultas")
            clean_prodi = {k: sanitize_for_mongo(v) for k, v in row.items() if k != "id_fakultas"}
            clean_prodi["fakultas"] = fakultas_map.get(fid)
            prodi_map[pid] = clean_prodi

        # 3. Ambil daftar id_kelas asli untuk referensi dummy yang realistis
        cur.execute("SELECT `id_kelas` FROM `kelas`")
        kelas_ids = [r["id_kelas"] for r in cur.fetchall()] or ["KLS00000001"]

        # 4. Load tabel anak asli (dikelompokkan per nim)
        krs_map = load_grouped_by_nim(cur, "krs", sanitize_for_mongo)
        khs_map = load_grouped_by_nim(cur, "khs", sanitize_for_mongo)
        presensi_map = load_grouped_by_nim(cur, "presensi", sanitize_for_mongo)
        tanskrip_map = load_grouped_by_nim(cur, "tanskrip", sanitize_for_mongo)

        # 5. Hapus collection lama supaya hanya tersisa 1 collection: mahasiswa
        for old_col in ["mahasiswa", "prodi", "fakultas", "krs", "khs", "presensi", "tanskrip", "war_krs_peserta"]:
            if old_col in mongo_db.list_collection_names():
                mongo_db.drop_collection(old_col)

        col = mongo_db[TARGET_COLLECTION]

        # 6. Stream mahasiswa per batch, embed prodi+fakultas+krs+khs+presensi+tanskrip
        total = 0
        dummy_idx = 1

        cur.execute("SELECT * FROM `mahasiswa`")
        with open(OUTPUT_JSON_FILE, "w", encoding="utf-8") as jf:
            jf.write("[\n")
            first = True

            while True:
                rows = cur.fetchmany(BATCH_SIZE)
                if not rows:
                    break

                mongo_docs = []
                for r in rows:
                    nim = r.get("nim")
                    id_prodi = r.get("id_prodi")
                    krs_list = list(krs_map.get(nim, []))
                    khs_list = list(khs_map.get(nim, []))
                    presensi_list = list(presensi_map.get(nim, []))
                    tanskrip_list = list(tanskrip_map.get(nim, []))

                    if FILL_EMPTY_WITH_DUMMY:
                        if not krs_list:
                            krs_list.append(make_dummy_krs(dummy_idx, kelas_ids))
                        if not khs_list:
                            khs_list.append(make_dummy_khs(dummy_idx))
                        if not presensi_list:
                            presensi_list.append(make_dummy_presensi(dummy_idx, kelas_ids))
                        if not tanskrip_list:
                            tanskrip_list.append(make_dummy_tanskrip(dummy_idx))
                        dummy_idx += 1

                    doc = {k: sanitize_for_mongo(v) for k, v in r.items() if k != "id_prodi"}
                    doc["prodi"] = prodi_map.get(id_prodi)
                    doc["krs"] = krs_list
                    doc["khs"] = khs_list
                    doc["presensi"] = presensi_list
                    doc["tanskrip"] = tanskrip_list
                    mongo_docs.append(doc)

                    if not first:
                        jf.write(",\n")
                    jf.write(json.dumps(doc, default=sanitize_for_json, ensure_ascii=False))
                    first = False

                col.insert_many(mongo_docs, ordered=False)
                total += len(mongo_docs)
                if total % 10000 == 0:
                    print(f"  progress: {total} dokumen terkirim...")

            jf.write("\n]\n")

        # 7. Buat index agar pencarian mahasiswa/prodi/fakultas cepat
        col.create_index([("nim", ASCENDING)], unique=True)
        col.create_index([("prodi.id_prodi", ASCENDING)])
        col.create_index([("prodi.fakultas.id_fakultas", ASCENDING)])

    print(f"\n[OK] Total dokumen di '{MONGO_DB_NAME}.{TARGET_COLLECTION}': {total}")
    print(f"     - Punya KRS     : {col.count_documents({'krs.0': {'$exists': True}})} mahasiswa")
    print(f"     - Punya KHS     : {col.count_documents({'khs.0': {'$exists': True}})} mahasiswa")
    print(f"     - Punya Presensi: {col.count_documents({'presensi.0': {'$exists': True}})} mahasiswa")
    print(f"     - Punya Tanskrip: {col.count_documents({'tanskrip.0': {'$exists': True}})} mahasiswa")
    print(f"     - Backup JSON   : {OUTPUT_JSON_FILE}")
    print("Collection yang ada di MongoDB sekarang:", sorted(mongo_db.list_collection_names()))

    sql_conn.close()
    mongo.close()
    print("Selesai!")


if __name__ == "__main__":
    main()
