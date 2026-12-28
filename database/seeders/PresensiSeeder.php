<?php

namespace Database\Seeders;

use Illuminate\Database\Seeder;
use Illuminate\Support\Facades\DB;

class PresensiSeeder extends Seeder
{
    /**
     * Run the database seeds.
     */
    public function run(): void
    {
        $kelasIds = DB::table('kelas')->pluck('id_kelas')->all();
        if ($kelasIds === []) {
            return;
        }

        $existingNims = array_flip(DB::table('presensi')->pluck('nim')->all());
        $statuses = ['Hadir', 'Hadir', 'Hadir', 'Izin', 'Sakit', 'Alpa'];
        $seq = 1;
        $batch = [];

        foreach (DB::table('mahasiswa')->orderBy('nim')->cursor() as $mhs) {
            if (isset($existingNims[$mhs->nim])) {
                continue;
            }

            $batch[] = [
                'id_presensi' => sprintf('PRS%08d', $seq++),
                'nim' => $mhs->nim,
                'id_kelas' => $kelasIds[array_rand($kelasIds)],
                'tanggal' => now()->subDays(random_int(0, 365))->format('Y-m-d'),
                'pertemuan_ke' => random_int(1, 14),
                'status_hadir' => $statuses[array_rand($statuses)],
            ];

            if (count($batch) >= 2000) {
                DB::table('presensi')->insertOrIgnore($batch);
                $batch = [];
            }
        }

        if ($batch !== []) {
            DB::table('presensi')->insertOrIgnore($batch);
        }
    }
}
