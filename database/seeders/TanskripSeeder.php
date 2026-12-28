<?php

namespace Database\Seeders;

use Illuminate\Database\Seeder;
use Illuminate\Support\Facades\DB;

class TanskripSeeder extends Seeder
{
    /**
     * Run the database seeds.
     */
    public function run(): void
    {
        $existingNims = array_flip(DB::table('tanskrip')->pluck('nim')->all());
        $seq = 1;
        $batch = [];

        foreach (DB::table('mahasiswa')->orderBy('nim')->cursor() as $mhs) {
            if (isset($existingNims[$mhs->nim])) {
                continue;
            }

            $batch[] = [
                'id_transkrip' => sprintf('TRS%08d', $seq++),
                'nim' => $mhs->nim,
                'ipk' => number_format(random_int(260, 400) / 100, 2, '.', ''),
                'total_sks_lulus' => random_int(20, 144),
                'tanggal_cetak' => now()->subDays(random_int(0, 730))->format('Y-m-d'),
            ];

            if (count($batch) >= 2000) {
                DB::table('tanskrip')->insertOrIgnore($batch);
                $batch = [];
            }
        }

        if ($batch !== []) {
            DB::table('tanskrip')->insertOrIgnore($batch);
        }
    }
}
