#!/bin/bash
# benchmark.sh — Runs the serial baseline and the parallel version across
# several thread counts, then computes speedup and efficiency for each.
#
# Usage: ./benchmark.sh <num_chains>
# Example: ./benchmark.sh 200000

set -e

NUM_CHAINS=${1:-200000}
RESULTS_CSV="benchmark_results.csv"

echo "Rainbow Table Generation Benchmark"
echo "Chains: $NUM_CHAINS"
echo "-----------------------------------"

# ---- Serial baseline (T1) ----
./serial_gen "$NUM_CHAINS" serial_bench.bin 2> serial_time.txt
T1=$(cat serial_time.txt)
echo "Serial baseline (T1): ${T1}s"

echo "threads,time_sec,speedup,efficiency" > "$RESULTS_CSV"
echo "1,$T1,1.0000,1.0000" >> "$RESULTS_CSV"

# ---- Parallel runs across thread counts ----
for THREADS in 2 4 8; do
    ./parallel_gen "$NUM_CHAINS" "parallel_bench_${THREADS}.bin" "$THREADS" 2> "ptime_${THREADS}.txt"
    TP=$(cat "ptime_${THREADS}.txt")
    SPEEDUP=$(python3 -c "print(f'{$T1/$TP:.4f}')")
    EFFICIENCY=$(python3 -c "print(f'{($T1/$TP)/$THREADS:.4f}')")
    echo "Threads=$THREADS  time=${TP}s  speedup=${SPEEDUP}x  efficiency=${EFFICIENCY}"
    echo "$THREADS,$TP,$SPEEDUP,$EFFICIENCY" >> "$RESULTS_CSV"
done

echo "-----------------------------------"
echo "Results written to $RESULTS_CSV"

# ---- Correctness check against the 4-thread run ----
echo ""
echo "Correctness check (serial vs. parallel, 4 threads):"
./verify serial_bench.bin parallel_bench_4.bin
