// FLAR2 offline packer and independent host reference decoder.
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <numeric>

using u8 = uint8_t;
using u16 = uint16_t;
using u32 = uint32_t;
constexpr u32 tile = 32 * 256;

// Three common exponents use two bits. The next six use 3..8 bits.
// Eight ones introduce a literal exponent. Pack MSB first into LE u32s.
extern "C" __declspec(dllexport) u32 encode(const u16* in, u32 n, u8* out, u8* keys) {
    u32 counts[256] = {};
    for (u32 i=0; i<n; ++i) {
        out[i] = (in[i]&127) | ((in[i]>>8)&128);
        ++counts[(in[i]>>7)&255];
    }
    u8 order[256];
    std::iota(order, order+256, 0);
    std::partial_sort(order, order+9, order+256, [&](u8 a,u8 b) {
        return counts[a] == counts[b] ? a < b : counts[a] > counts[b];
    });
    u32 bits[256], width[256];
    for (u32 i=0; i<256; ++i) {
        u8 x = order[i];
        if (i < 9) keys[i] = x;
        width[x] = i < 3 ? 2 : (i < 9 ? i : 16);
        bits[x] = i < 3 ? i : (i < 9 ? (1u<<i)-2 : 0xff00u+x);
    }
    u32 threads = ((n+tile-1)/tile)*32;
    auto offsets = reinterpret_cast<u32*>(out+n);
    auto stream = offsets+threads+1;
    u32 used = 0, pos = 0, cache = 0;
    for (u32 lane=0; lane<threads; ++lane) {
        offsets[lane] = pos*32 + used;
        u32 start = (lane/32)*tile;
        for (u32 j=start+lane%32; j<std::min(n,start+tile); j+=32) {
            u32 e = (in[j]>>7)&255, w = width[e], v = bits[e];
            if (used+w < 32) {
                cache = (cache<<w) | v;
                used += w;
            } else {
                used += w-32;
                stream[pos++] = (cache << (w-used)) | (v >> used);
                cache = v & ((1u<<used)-1);
            }
        }
    }
    offsets[threads] = pos*32 + used;
    if (used) stream[pos++] = cache<<(32-used);
    stream[pos++] = 0;  // safe lookahead at the end
    return n + 4*(threads+1+pos);
}


extern "C" __declspec(dllexport) int decode(const u8* in,u32 bytes,u32 n,const u8* keys,u16* out) {
 u32 threads=((n+tile-1)/tile)*32, header=n+4*(threads+1);
 if(bytes<header+8||(bytes&3)) return 1;
 auto offsets=reinterpret_cast<const u32*>(in+n);
 auto stream=offsets+threads+1;
 if(offsets[0]||(offsets[threads]+31ull)/32+1!=(bytes-header)/4) return 2;
 u16 table[256];
 for(u32 i=0;i<255;++i) {
   u32 prefix=i>>6, k=prefix, len=2;
   if(prefix==3){len=3;while(i&(1u<<(8-len)))++len;k=len;}
   table[i]=u16((keys[k]<<7)|len);
 }
 table[255]=16;
 auto word=[&](u32 j,u32& at,u32 limit) {
   if(at>=limit) return false;
   uint64_t pair=(uint64_t(stream[at/32])<<32)|stream[at/32+1];
   u32 look=u32(pair>>(48-(at&31)))&65535;
   u32 pre=look>>8;
   u16 k=pre==255?u16(((look&255)<<7)|16):table[pre];
   at+=k&31;
   out[j]=u16((in[j]&127)|((in[j]&128)<<8)|(k&0x7f80));
   return true;
 };

 for(u32 lane=0;lane<threads;lane+=32) {
   u32 at[32],limit[32];
   for(u32 k=0;k<32;++k){
      at[k]=offsets[lane+k];limit[k]=offsets[lane+k+1];
      if(at[k]>limit[k]||limit[k]>offsets[threads])return 3;
   }
   u32 start=lane/32*tile,end=std::min(n,start+tile);
   for(u32 row=start;row<end;row+=32)
      for(u32 k=0;k<std::min(32u,end-row);++k)
         if(!word(row+k,at[k],limit[k]))return 4;
   for(u32 k=0;k<32;++k)if(at[k]!=limit[k])return 5;
 }
 return 0;
}
