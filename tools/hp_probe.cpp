// Standalone Linux / MuMu smoke test using the production worker.
#include "../p4a/hp.cpp"
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static double epoch;
static int duration;
static uint64_t rows[64][360];
static int errors[64];
static double usage[64];
static double cpu() {
    timespec t;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t);
    return t.tv_sec+t.tv_nsec*1e-9;
}
static void *run(void *arg) {
    int id=(intptr_t)arg;
    double begin=cpu();
    errors[id]=hp_run(epoch,duration,rows[id])<=0;
    usage[id]=cpu()-begin;
    return nullptr;
}
int main(int argc,char **argv) {
    if (argc==1) {
        for (int i=0;i<count;i++) {
            int slot=-1;
            int steps=hp_flight(i,&slot);
            printf("%d %d %d\n",i,steps,slot);
        }
        return 0;
    }
    if (argc!=3) return 1;
    int n=atoi(argv[1]);
    duration=atoi(argv[2]);
    if (n<1 || n>64 || duration<1 || duration>360) return 2;
    pthread_t threads[64];
    epoch=hp_now();
    for (intptr_t i=0;i<n;i++)
        if (pthread_create(threads+i,nullptr,run,(void*)i)) return 3;
    for (int i=0;i<n;i++) {
        pthread_join(threads[i],nullptr);
        if (errors[i]) return 4;
    }
    printf("workers,worker,cpu_seconds,second,steps\n");
    for (int i=0;i<n;i++) for (int s=0;s<duration;s++)
        printf("%d,%d,%.6f,%d,%llu\n",n,i,usage[i],s+1,(unsigned long long)rows[i][s]);
}
