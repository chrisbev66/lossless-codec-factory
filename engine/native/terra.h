#ifndef TERRA_HYBRID_H
#define TERRA_HYBRID_H
#ifdef TERRA_NATIVE
#if !defined(_MSC_VER) || !defined(_M_X64)
#error Native target requires Microsoft x64
#endif
typedef unsigned __int64 size_t;
typedef unsigned char uint8_t;
typedef unsigned short uint16_t;
typedef unsigned int uint32_t;
typedef unsigned __int64 uint64_t;
typedef __int64 int64_t;
#else
#include <stddef.h>
#include <stdint.h>
#endif
#ifdef __cplusplus
extern "C" {
#endif
/* Research formats TH01/02/03. Non-overlapping buffers; 32 MiB maximum input.
   Nonnegative return = bytes written; negative = invalid input, capacity
   error or allocation failure. Discard output after an error. */
enum { TH_AUTO=0, TH_CAN=1, TH_MOTION=2, TH_FAST=3, TH_BF16=4, TH_MAX=5, TH_MIX=6 };
size_t th_bound(size_t size);
int64_t th_encode(const uint8_t *src,size_t size,uint8_t *dst,size_t cap,unsigned mode);
int64_t th_decode(const uint8_t *src,size_t size,uint8_t *dst,size_t cap);
#ifdef TERRA_NATIVE
/* Synchronous Windows x64 batch. Every input is one independent frame/job.
   Outputs must be disjoint from each other, all inputs and the job array.
   mode is ignored on decode. workers=1..8 including caller. Returns number
   of failed jobs, or -1 for invalid batch arguments. Discard failed outputs. */
struct th_job {
    const uint8_t* src;
    size_t size;
    uint8_t* dst;
    size_t cap;
    unsigned mode;
    int64_t result;
};
int th_batch(th_job* jobs,unsigned count,unsigned workers,unsigned decode);
#endif
#ifdef __cplusplus
}
#endif
#endif

