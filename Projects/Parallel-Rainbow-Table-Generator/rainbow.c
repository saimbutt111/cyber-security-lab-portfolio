#include "rainbow.h"
#include "md5.h"
#include <string.h>

static const char charset[] = CHARSET;

void index_to_password(uint64_t index, char out[PW_LEN + 1]) {
    for (int i = PW_LEN - 1; i >= 0; i--) {
        out[i] = charset[index % CHARSET_SIZE];
        index /= CHARSET_SIZE;
    }
    out[PW_LEN] = '\0';
}

uint64_t reduce_hash(const unsigned char hash[16], int step) {
    /* Combine the first 8 bytes of the hash with the step number so that
     * each position in a chain uses a distinct reduction function, then
     * fold the result into the valid keyspace range. */
    uint64_t h = 0;
    for (int i = 0; i < 8; i++) {
        h = (h << 8) | hash[i];
    }
    h = h ^ ((uint64_t)step * 0x9E3779B97F4A7C15ULL); /* mix in the step */
    return h % KEYSPACE_SIZE;
}

void run_chain(uint64_t start_index, unsigned char end_hash[16]) {
    char pw[PW_LEN + 1];
    uint64_t current = start_index;
    unsigned char digest[16];

    for (int step = 0; step < CHAIN_LEN; step++) {
        index_to_password(current, pw);
        md5_hash((const unsigned char *)pw, PW_LEN, digest);
        current = reduce_hash(digest, step);
    }
    /* The chain's "end" is the hash of the very last password in the chain,
     * computed one more time for clarity and consistency with lookup. */
    index_to_password(current, pw);
    md5_hash((const unsigned char *)pw, PW_LEN, digest);
    memcpy(end_hash, digest, 16);
}

int chain_cmp(const void *a, const void *b) {
    const Chain *ca = (const Chain *)a;
    const Chain *cb = (const Chain *)b;
    return memcmp(ca->end_hash, cb->end_hash, 16);
}
