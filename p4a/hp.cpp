// Deterministic benchmark variant of danzhu/physics.py. No rendering or sound.
#include <math.h>
#include <stdint.h>
#include "hp_board.h"
#ifdef _WIN32
#include <windows.h>
#define API extern "C" __declspec(dllexport)
#else
#include <time.h>
#define API extern "C" __attribute__((visibility("default")))
#endif

API double hp_now() {
#ifdef _WIN32
    LARGE_INTEGER t, f;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return double(t.QuadPart)/f.QuadPart;
#else
    timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec*1e-9;
#endif
}

#if defined(_MSC_VER)
#define HP_INLINE __forceinline
#else
#define HP_INLINE inline __attribute__((always_inline))
#endif

API int hp_engine_version() { return 2; }

static double clamp(double x, double lo, double hi) {
    return x < lo ? lo : x > hi ? hi : x;
}

struct Ball {
    double x, y, vx, vy;
    const double *last;

    void reflect(double nx, double ny, double e) {
        double vn = vx*nx + vy*ny;
        if (vn < 0) {
            vx -= (1+e)*vn*nx;
            vy -= (1+e)*vn*ny;
        }
    }

    HP_INLINE void rect(const double *w, double e) {
        if (y < w[1]-BALL_R || y > w[3]+BALL_R) return;
        double cx=clamp(x,w[0],w[2]), cy=clamp(y,w[1],w[3]);
        double dx=x-cx, dy=y-cy, d2=dx*dx+dy*dy;
        if (d2 >= BALL_R*BALL_R) return;
        double d=sqrt(d2), nx, ny;
        if (d > 1e-9) {
            nx=dx/d; ny=dy/d;
        } else {
            double l=x-w[0], r=w[2]-x, t=y-w[1], b=w[3]-y;
            double m=fmin(fmin(l,r),fmin(t,b));
            nx=m==l ? -1 : m==r ? 1 : 0;
            ny=nx ? 0 : m==t ? -1 : 1;
        }
        x=cx+nx*BALL_R; y=cy+ny*BALL_R;
        bool ceiling=w[1]==0 && w[3]==WALL && vx*nx+vy*ny < 0;
        reflect(nx,ny,e);
        if (ceiling && vy < 180) vy=180; // fixed zero tilt
    }

    HP_INLINE void arc(const double *w) {
        constexpr double radius=BALL_R*ARC_VISUAL;
        if (y < w[3]-radius || y > w[1]+radius) return;
        double dx=w[2]-w[0], dy=w[3]-w[1];
        double t=clamp(((x-w[0])*dx+(y-w[1])*dy)/(dx*dx+dy*dy),0,1);
        double cx=w[0]+t*dx, cy=w[1]+t*dy, ox=x-cx, oy=y-cy;
        double d2=ox*ox+oy*oy;
        if (d2 >= radius*radius) return;
        double d=sqrt(d2), nx=d>1e-9 ? ox/d : 0, ny=d>1e-9 ? oy/d : -1;
        if (vx*nx+vy*ny >= 0) return;
        x=cx+nx*radius; y=cy+ny*radius;
        reflect(nx,ny,1);
    }

    HP_INLINE void peg(const double *p) {
        constexpr double rr=BALL_R+PEG_R;
        double dy=y-p[1];
        if (fabs(dy)>rr) return;
        double dx=x-p[0], d2=dx*dx+dy*dy;
        if (d2>=rr*rr) return;
        double d=sqrt(d2), nx=d>1e-9 ? dx/d : 1, ny=d>1e-9 ? dy/d : 0;
        x=p[0]+nx*rr; y=p[1]+ny*rr;
        double vn=-(vx*nx+vy*ny), before=vy;
        if (vn<=0) return;
        bool side=fabs(nx)>fabs(ny);
        double e=side ? E_SIDE : E_SLOW-(E_SLOW-E_FAST)*clamp(vn/E_VREF,0,1);
        // Neutral jitter and restitution multiplier, identical for every worker.
        double norm=hypot(nx,ny);
        reflect(nx/norm,ny/norm,e);
        if (last==p && !side) {
            vy=fmax(vy,PEG_BOUNCE_VY_MIN);
            if (vx!=0) vx=copysign(fmax(fabs(vx),PEG_CROWN_ESCAPE),vx);
        }
        vy=fmax(vy,-PEG_BOUNCE_VY_MAX);
        if (vy>=0) vy=fmax(vy,fmax(PEG_BOUNCE_VY_MIN,before*PEG_KEEP_VY));
        vx=clamp(vx,-PEG_REFLECT_VX_MAX,PEG_REFLECT_VX_MAX);
        if (side && vy>=0) vy=fmax(vy,PEG_MIN_ESCAPE);
        if (PEG_SPRINT && p[1]==570) {
            vx*=0.7;
            if (vy>=0) vy=fmax(vy,160);
        }
        vx*=PEG_FRICTION; vy*=PEG_FRICTION_VY;
        last=p;
    }

    int step() {
        constexpr double dt=FIXED_DT/SUBSTEPS;
        for (int j=0;j<SUBSTEPS;j++) {
            vy+=G*dt;
            double speed=hypot(vx,vy);
            if (speed>VMAX) { vx*=VMAX/speed; vy*=VMAX/speed; }
            x+=vx*dt; y+=vy*dt;
            for (auto &w:walls) if (w[1]!=FLOOR) rect(w,WALL_E);
            for (auto &a:deflectors) arc(a);
            for (auto &p:pegs) peg(p);
            for (auto &w:dividers) rect(w,E);
            if (y+BALL_R>=FLOOR-0.5)
                return int(clamp((x-FIELD_L)/SLOT_W,0,NUM_SLOTS-1));
        }
        return -1;
    }
};

constexpr int count=sizeof(speeds)/sizeof(*speeds);
API int hp_flight(int index, int *slot) {
    if (index<0 || index>=count) return 0;
    // One volatile input per flight prevents reuse of a precomputed result.
    const volatile double *input = speeds;
    Ball b{PLUNGER_X,PLUNGER_Y,0,-input[index],nullptr};
    for (int i=1;i<=4000;i++) {
        *slot=b.step();
        if (*slot>=0) return i;
    }
    return 0;
}

// One call per worker. Count completed flights against a common wall clock.
// Positive return value counts completed flights, negative values indicate errors.
// Caller supplies ceil(seconds) zero-initialized buckets.
API int hp_run(double start,double seconds,uint64_t *steps) {
    // Independent V2 answers checked against the Python simulation in tests/native_hp.py.
    static constexpr int reference[]={286,269,271,206,181,365,288,190,225,183,237,241,273,226,335,196};
    static constexpr int slots[]={8,2,0,3,3,1,1,6,3,4,3,6,1,0,5,3};
    static_assert(sizeof(reference)/sizeof(int)==count && sizeof(slots)==sizeof(reference));
    int index=0, slot, flights=0;
    double now=hp_now();
    while (now<start+seconds) {
        int frames=hp_flight(index,&slot);
        if (frames!=reference[index] || slot!=slots[index]) return -2;
        now=hp_now();
        if (now>=start && now<start+seconds) {
            steps[int(now-start)]+=frames;
            ++flights;
        }
        index=(index+1)%count;
    }
    return flights;
}
