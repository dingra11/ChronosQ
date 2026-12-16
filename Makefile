CXX ?= g++
CXXFLAGS ?= -std=c++20 -O3 -Wall -Wextra -Wpedantic -pthread
.PHONY: all test clean
all: build/chronosq
build/chronosq: core/main.cpp core/book.hpp
	mkdir -p build
	$(CXX) $(CXXFLAGS) core/main.cpp -o $@
test: all
	./build/chronosq selftest
	python3 -m unittest discover -s tests -v
clean:
	rm -rf build
