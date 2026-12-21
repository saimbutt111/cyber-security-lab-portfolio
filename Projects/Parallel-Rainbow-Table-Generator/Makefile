CC = gcc
CFLAGS = -O2 -Wall
OMPFLAGS = -fopenmp

all: serial_gen parallel_gen verify

serial_gen: serial_gen.c rainbow.c md5.c
	$(CC) $(CFLAGS) -o serial_gen serial_gen.c rainbow.c md5.c

parallel_gen: parallel_gen.c rainbow.c md5.c
	$(CC) $(CFLAGS) $(OMPFLAGS) -o parallel_gen parallel_gen.c rainbow.c md5.c

verify: verify.c rainbow.c md5.c
	$(CC) $(CFLAGS) -o verify verify.c rainbow.c md5.c

clean:
	rm -f serial_gen parallel_gen verify *.bin

.PHONY: all clean
