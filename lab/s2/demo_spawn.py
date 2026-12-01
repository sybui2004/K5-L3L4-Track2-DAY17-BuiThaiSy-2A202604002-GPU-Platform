"""Run me:  python run.py s2 spawn      (or: python -m lab.s2.demo_spawn)

Compute squares in a process pool using the spawn start method.
"""
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor

def square(x):
    return x * x


if __name__ == "__main__":
    mp.set_start_method("spawn", force=True)
    print(f"pid {os.getpid()} starting a pool")
    with ProcessPoolExecutor(2) as pool:
        print(list(pool.map(square, range(8))))
