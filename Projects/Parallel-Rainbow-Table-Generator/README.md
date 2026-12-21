# Parallel Rainbow Table Generator and Cracker

Mid-Progress build: working serial baseline, parallel (OpenMP) version,
correctness verification, and a benchmark script for speedup/efficiency.

## Requirements
- Linux
- `gcc` (supports OpenMP out of the box on most distros)
- No external libraries needed — MD5 is implemented from scratch in `md5.c`

## Build everything
```bash
make
```
This builds four programs: `serial_gen`, `parallel_gen`, `verify`, `crack`.

## 1. Run the serial baseline
```bash
./serial_gen <num_chains> <output_file>
# Example:
./serial_gen 200000 serial_table.bin
```
Prints the time taken (T1) — this is your serial baseline.

## 2. Run the parallel version
```bash
./parallel_gen <num_chains> <output_file> [num_threads]
# Example (4 threads):
./parallel_gen 200000 parallel_table.bin 4
```
If you omit `num_threads`, it uses all cores available on your machine.

## 3. Verify correctness
```bash
./verify serial_table.bin parallel_table.bin
```
Should print `PASS: parallel table matches serial table exactly`.
This is your correctness verification — proof the parallel version computes
the same chains as the serial one, just faster.

## 4. Crack a password
```bash
# Hash a word yourself and try to crack it (good for live demo):
./crack parallel_table.bin --word abc1

# Or crack an arbitrary 32-character hex MD5 hash:
./crack parallel_table.bin 23734cd52ad4a4fb877d8a1e26e5df5f
```

## 5. Run the full benchmark (speedup & efficiency)
```bash
chmod +x benchmark.sh
./benchmark.sh 200000
```
This runs the serial baseline once, then the parallel version with 2, 4, and
8 threads, and prints a table of time / speedup / efficiency. Results are
also saved to `benchmark_results.csv` — you can open this in Excel/Sheets
to make the speedup graph for your report.

**Important:** run this on your own multi-core laptop, not in a restricted
single-core environment — speedup will only show up where multiple real
cores are available.

## How it works (quick recap)
- `PW_LEN` / `CHARSET` / `KEYSPACE_SIZE` in `rainbow.h` define the password
  space (currently: 4-character lowercase+digit passwords, ~1.68M total).
- `CHAIN_LEN` in `rainbow.h` controls how many hash/reduce steps are in each
  chain (currently 1000). More chains and longer chains = better cracking
  coverage, but longer generation time.
- `serial_gen.c` / `parallel_gen.c` build the table; the only difference
  between them is the `#pragma omp parallel for` on the main loop.
- `crack.c` implements the standard rainbow-table lookup algorithm: it
  guesses the target hash's position in a chain, replays forward to the
  chain's end, checks the table for a match, then regenerates the matching
  chain from its start to confirm and recover the real password.

## What's left for the Final Submission
- Salting demonstration (hash a password *with* a salt and show the same
  table fails to crack it)
- Full analysis write-up: Amdahl's law discussion, bottleneck analysis
  (load imbalance, memory effects), limitations & future work
- Larger-scale benchmark run and graphs for the report
