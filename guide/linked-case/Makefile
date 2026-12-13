# Run in an empty 'build' directory with make -f ../Makefile PROFILE=Debug.
PROFILE ?= Debug
CC = clang-17
AR = ar
AR_OP = rcs
ifeq ($(PROFILE),Debug)
FLAGS = -std=c11 -O0
VALUE = 10
else ifeq ($(PROFILE),Release)
FLAGS = -std=c17 -O3
VALUE = 20
else
$(error Expected Debug or Release)
endif
FLAGS += -DROLE=9 -UROLE -I"../include files" -I.
all:
	@sed 's/@BASE@/$(VALUE)/' ../setup.h.in > setup.h
	$(CC) $(FLAGS) -c ../convert.c -o convert.o
	$(AR) $(AR_OP) route.a convert.o
	$(CC) $(FLAGS) -DROLE=1 -c ../meter.c -o recorder.o
	$(CC) recorder.o route.a -lm -o recorder
	$(CC) $(FLAGS) -DROLE=2 -c ../meter.c -o monitor.o
	$(CC) monitor.o route.a -lm -o monitor
