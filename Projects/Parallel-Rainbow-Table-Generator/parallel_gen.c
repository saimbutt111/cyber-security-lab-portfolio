/*
 * parallel_gen.c — Parallel rainbow table generation using OpenMP.
 *
 * This is the SAME algorithm as serial_gen.c. The only change is the
 * #pragma omp parallel for on the main chain-generation loop, since each
 * chain is computed completely independently of every other chain
 * (no shared state, no synchronization needed between iterations).
 *
 * Usage: ./parallel_gen <num_chains> <output_file> [num_threads]
 */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <omp.h>
#include "rainbow.h"

int main(int argc, char *argv[]) {
    if (argc < 3) {
        fprintf(stderr, "Usage: %s <num_chains> <output_file> [num_threads]\n", argv[0]);
        return 1;
    }
    uint64_t num_chains = strtoull(argv[1], NULL, 10);
    const char *outfile = argv[2];
    int num_threads = (argc >= 4) ? atoi(argv[3]) : omp_get_max_threads();
    omp_set_num_threads(num_threads);

    Chain *table = malloc(num_chains * sizeof(Chain));
    if (!table) {
        fprintf(stderr, "Memory allocation failed\n");
        return 1;
    }

    double t0 = omp_get_wtime();

    #pragma omp parallel for schedule(static)
    for (uint64_t i = 0; i < num_chains; i++) {
        uint64_t start_index = (i * (KEYSPACE_SIZE / num_chains)) % KEYSPACE_SIZE;
        table[i].start_index = start_index;
        run_chain(start_index, table[i].end_hash);
    }

    double t1 = omp_get_wtime();
    double elapsed = t1 - t0;

    FILE *f = fopen(outfile, "wb");
    if (!f) {
        fprintf(stderr, "Could not open output file\n");
        free(table);
        return 1;
    }
    fwrite(table, sizeof(Chain), num_chains, f);
    fclose(f);
    free(table);

    printf("[parallel] chains=%llu threads=%d time=%.4f sec -> %s\n",
           (unsigned long long)num_chains, num_threads, elapsed, outfile);
    fprintf(stderr, "%.6f\n", elapsed);
    return 0;
}
