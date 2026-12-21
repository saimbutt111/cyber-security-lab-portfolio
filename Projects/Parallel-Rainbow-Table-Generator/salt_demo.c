/*
 * salt_demo.c — Demonstrates why salting defeats a rainbow table attack.
 *
 * The rainbow table was built for plain MD5(password). This program:
 *   1. Hashes a password with NO salt and cracks it (should succeed,
 *      since the table was built for exactly this case).
 *   2. Hashes the SAME password WITH a salt appended, i.e. MD5(password+salt),
 *      and tries to crack that instead (should fail, since the table was
 *      never built for salted hashes at all).
 *
 * Usage: ./salt_demo <table_file> <password> <salt>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rainbow.h"
#include "md5.h"

static Chain *load_table(const char *path, uint64_t *count_out) {
    FILE *f = fopen(path, "rb");
    if (!f) {
        fprintf(stderr, "Could not open table file: %s\n", path);
        exit(1);
    }
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint64_t count = size / sizeof(Chain);
    Chain *table = malloc(count * sizeof(Chain));
    if (fread(table, sizeof(Chain), count, f) != count) {
        fprintf(stderr, "Warning: short read while loading table\n");
    }
    fclose(f);
    *count_out = count;
    return table;
}

/* Same lookup algorithm as crack.c */
static int crack_hash(const unsigned char target[16], Chain *table, uint64_t n,
                       char found_password[PW_LEN + 1]) {
    for (int k = CHAIN_LEN - 1; k >= 0; k--) {
        unsigned char cur_hash[16];
        memcpy(cur_hash, target, 16);
        for (int s = k; s < CHAIN_LEN; s++) {
            uint64_t idx = reduce_hash(cur_hash, s);
            char pw[PW_LEN + 1];
            index_to_password(idx, pw);
            md5_hash((const unsigned char *)pw, PW_LEN, cur_hash);
        }
        Chain key;
        memcpy(key.end_hash, cur_hash, 16);
        Chain *match = bsearch(&key, table, n, sizeof(Chain), chain_cmp);
        if (!match) continue;

        uint64_t current = match->start_index;
        for (int step = 0; step < CHAIN_LEN; step++) {
            char pw[PW_LEN + 1];
            index_to_password(current, pw);
            unsigned char h[16];
            md5_hash((const unsigned char *)pw, PW_LEN, h);
            if (memcmp(h, target, 16) == 0) {
                strcpy(found_password, pw);
                return 1;
            }
            current = reduce_hash(h, step);
        }
    }
    return 0;
}

int main(int argc, char *argv[]) {
    if (argc != 4) {
        fprintf(stderr, "Usage: %s <table_file> <password> <salt>\n", argv[0]);
        fprintf(stderr, "Example: %s parallel_table.bin abc1 x7Q9\n", argv[0]);
        return 1;
    }
    const char *table_file = argv[1];
    const char *password = argv[2];
    const char *salt = argv[3];

    uint64_t n;
    Chain *table = load_table(table_file, &n);
    qsort(table, n, sizeof(Chain), chain_cmp);

    printf("================================================================\n");
    printf(" Salting Demonstration\n");
    printf("================================================================\n\n");

    /* --- Case 1: no salt --- */
    unsigned char hash_nosalt[16];
    md5_hash((const unsigned char *)password, strlen(password), hash_nosalt);
    char hex1[33];
    md5_to_hex(hash_nosalt, hex1);
    printf("[1] WITHOUT salt:\n");
    printf("    MD5(\"%s\") = %s\n", password, hex1);

    char found1[PW_LEN + 1] = "";
    int ok1 = crack_hash(hash_nosalt, table, n, found1);
    if (ok1) {
        printf("    Result: CRACKED -> \"%s\"  (rainbow table succeeds)\n\n", found1);
    } else {
        printf("    Result: NOT FOUND (unexpected — try a password that fits "
               "the table's keyspace/length)\n\n");
    }

    /* --- Case 2: with salt --- */
    char salted[256];
    snprintf(salted, sizeof(salted), "%s%s", password, salt);
    unsigned char hash_salted[16];
    md5_hash((const unsigned char *)salted, strlen(salted), hash_salted);
    char hex2[33];
    md5_to_hex(hash_salted, hex2);
    printf("[2] WITH salt (\"%s\" appended):\n", salt);
    printf("    MD5(\"%s\") = %s\n", salted, hex2);

    char found2[PW_LEN + 1] = "";
    int ok2 = crack_hash(hash_salted, table, n, found2);
    if (ok2) {
        printf("    Result: CRACKED -> \"%s\"  (unexpected false positive)\n\n", found2);
    } else {
        printf("    Result: NOT FOUND -> salting defeats the rainbow table attack\n\n");
    }

    printf("================================================================\n");
    printf(" Conclusion: the table was pre-computed for plain MD5(password).\n");
    printf(" Appending a salt changes the hash completely (MD5 has no\n");
    printf(" similarity-preserving structure), so none of the pre-computed\n");
    printf(" chains lead to it. The attacker would need a brand new table\n");
    printf(" per salt value, which defeats the entire point of precomputing\n");
    printf(" one table in advance.\n");
    printf("================================================================\n");

    free(table);
    return 0;
}
