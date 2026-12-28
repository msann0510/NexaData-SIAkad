<?php

namespace Database\Seeders;

use Illuminate\Database\Seeder;
use Illuminate\Support\Facades\DB;

class KhSeeder extends Seeder
{
    /**
     * Run the database seeds.
     */
    public function run(): void
    {
        $existingNims = array_flip(DB::table('khs')->pluck('nim')->all());
        $seq = 1;
        $batch = [];

        foreach (DB::table('mahasiswa')->orderBy('nim')->cursor() as $mhs) {
            if (isset($existingNims[$mhs->nim])) {
                continue;
            }

            $batch[] = [
                'id_khs' => sprintf('KHS%08d', $seq++),
                'nim' => $mhs->nim,
                'semester' => random_int(1, 8),
                'ips' => number_format(random_int(250, 400) / 100, 2, '.', ''),
                'total_sks' => random_int(18, 24),
            ];

            if (count($batch) >= 2000) {
                DB::table('khs')->insertOrIgnore($batch);
                $batch = [];
            }
        }

        if ($batch !== []) {
            DB::table('khs')->insertOrIgnore($batch);
        }
    }
}
