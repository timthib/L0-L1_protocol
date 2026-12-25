# 010: which threads are burning CPU in G3? (read-only, about 1 min; do not stop G3)

G3 (pid 3879145) still has 99 threads and uses ~30 cores while writing only ~27 files/min. Off the server the same stage
runs with 6 threads. Post the outputs of:
```
PID=3879145
for t in /proc/$PID/task/*; do cat $t/comm; done | sort | uniq -c | sort -rn | head
top -H -b -n1 -p $PID | head -25
grep -oE '[^/ ]*(gomp|iomp|omp|openblas|mkl|blis|tbb)[^/ ]*\.so[^ ]*' /proc/$PID/maps | sort -u
tr '\0' '\n' < /proc/$PID/environ | grep -iE 'THREAD|OMP|KMP|MKL|BLAS|GOMP'
$P -c "import numpy; numpy.show_config()" 2>&1 | grep -iE 'blas|lapack|name|openmp|threading' | head -20
```
Do not stop or change anything. Keep 009 going: lock on pass.
