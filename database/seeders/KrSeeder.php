<?php

namespace Database\Seeders;

use Illuminate\Database\Seeder;
use Illuminate\Support\Facades\DB;

class KrSeeder extends Seeder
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

        $existingNims = array_flip(DB::table('krs')->pluck('nim')->all());
        $statuses = ['Disetujui', 'Menunggu', 'Ditolak'];
        $seq = 1;
        $batch = [];

        foreach (DB::table('mahasiswa')->orderBy('nim')->cursor() as $mhs) {
            if (isset($existingNims[$mhs->nim])) {
                continue;
            }

            $batch[] = [
                'id_krs' => sprintf('KRS%08d', $seq++),
                'nim' => $mhs->nim,
                'id_kelas' => $kelasIds[array_rand($kelasIds)],
                'semester' => random_int(1, 8),
                'tanggal_krs' => now()->subDays(random_int(0, 730))->format('Y-m-d'),
                'status_krs' => $statuses[array_rand($statuses)],
            ];

            if (count($batch) >= 2000) {
                DB::table('krs')->insertOrIgnore($batch);
                $batch = [];
            }
        }

        if ($batch !== []) {
            DB::table('krs')->insertOrIgnore($batch);
        }
    }
}
