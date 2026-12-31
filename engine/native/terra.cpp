// TH01 research implementation. See FORMAT.md for byte order and limits.
#include "terra.h"
#ifdef TERRA_NATIVE
#include "native/storage.h"
namespace op=terra_native;
#else
#include <algorithm>
#include <array>
#include <cstring>
#include <stdexcept>
#include <vector>
namespace op=std;
#endif

namespace {
using Byte=uint8_t;
using Bytes=op::vector<Byte>;
using U=uint32_t;
constexpr size_t LIMIT=32u<<20, BLOCK=65532;
void require(bool ok) {
#ifdef TERRA_NATIVE
    if(!ok) throw -1;
#else
    if(!ok) throw std::runtime_error("invalid TH01 input");
#endif
}
template<class... Args> Bytes prefix(Args... args) {
    Bytes b;
    b.reserve(sizeof...(args));
    (b.push_back(Byte(args)),...);
    return b;
}
U load(const Byte* p,unsigned n=4) {
    U x=0;
    for(unsigned j=0;j<n;j++) x|=U(p[j])<<(8*j);
    return x;
}
void append(Bytes& b,U x,unsigned n=4) {
    for(unsigned i=0;i<n;i++) b.push_back(Byte(x>>(8*i)));
}
struct Reader {
    const Byte* p;
    size_t left;
    const Byte* take(size_t n) {
        require(n<=left);
        auto a=p; p+=n; left-=n; return a;
    }
    U get(unsigned n=1) { return load(take(n),n); }
};
U crc32(const Byte* p,size_t n) {
    static const auto table=[] {
        op::array<U,256> a{};
        for(U i=0;i<256;i++) {
            U x=i;
            for(int j=0;j<8;j++) x=(x>>1)^((0u-(x&1))&0xedb88320u);
            a[i]=x;
        }
        return a;
    }();
    U x=~0u;
    for(size_t i=0;i<n;i++) x=(x>>8)^table[(x^p[i])&255];
    return ~x;
}

// Byte-renormalized range ANS, one model per stream. A stream always
// includes its representation tag; no model or dictionary is shared.
constexpr U SCALE=4096, LOW=1u<<23;
using Dist=op::array<U,256>;
Bytes pack(const Bytes& in,bool entropy) {
    Bytes raw=prefix(0);
    raw.insert(raw.end(),in.begin(),in.end());
    if(!entropy || in.size()<4) return raw;
    Dist f{},base{};
    for(Byte c:in) ++f[c];
    U used=0,top=0;
    for(U i=0;i<256;i++) {
        if(f[i]) ++used;
        if(f[i]>f[top]) top=i;
    }
    if(used==1) return prefix(1,top);
    if(3*used+7>=in.size()) return raw;
    U total=0;
    for(U& count:f) if(count) {
        count=op::max<U>(1,U(uint64_t(count)*SCALE/in.size()));
        total+=count;
    }
    if(total<SCALE) f[top]+=SCALE-total;
    while(total>SCALE) {
        --*op::max_element(f.begin(),f.end());
        --total;
    }
    Bytes out=prefix(2,used-1);
    U cumulative=0;
    for(U i=0;i<256;i++) if(f[i]) {
        base[i]=cumulative;
        cumulative+=f[i];
        out.push_back(Byte(i)); append(out,f[i],2);
    }
    Bytes tail;
    U state=LOW;
    for(size_t i=in.size();i--;) {
        U freq=f[in[i]];
        while(state>=((LOW/SCALE)<<8)*freq) {
            tail.push_back(Byte(state)); state>>=8;
        }
        state=(state/freq)*SCALE+state%freq+base[in[i]];
    }
    append(out,state);
    out.reserve(out.size()+tail.size());
    for(size_t i=tail.size();i--;) out.push_back(tail[i]);
    return out.size()<raw.size()?out:raw;
}
Bytes unpack(Reader& r,size_t n) {
    U tag=r.get();
    if(!tag) { auto a=r.take(n); return Bytes(a,a+n); }
    if(tag==1) return Bytes(n,Byte(r.get()));
    require(tag==2);
    U used=r.get()+1, sum=0;
    Dist f{},base{};
    op::array<Byte,SCALE> symbol{};
    for(U i=0;i<used;i++) {
        U c=r.get(),freq=r.get(2);
        require(!f[c] && freq && freq<=SCALE-sum);
        f[c]=freq; base[c]=sum;
        op::fill_n(symbol.begin()+sum,freq,Byte(c)); sum+=freq;
    }
    U x=r.get(4);
    require(sum==SCALE && x>=LOW && x<(LOW<<8));
    Bytes out(n);
    for(Byte& c:out) {
        U q=x&(SCALE-1);
        c=symbol[q];
        x=f[c]*(x/SCALE)+q-base[c];
        while(x<LOW) x=(x<<8)|r.get();
    }
    require(x==LOW);
    return out;
}

// Bounded dictionary search. Store match commands separately from literals.
void length(Bytes& b,U v) {
    while(v>=128) { b.push_back(Byte(v|128)); v>>=7; }
    b.push_back(Byte(v));
}
U length(Reader& r) {
    U x=0;
    for(unsigned i=0;i<3;i++) {
        U v=r.get(); x|=(v&127)<<(7*i);
        if(v<128) return x;
    }
    require(false); return 0;
}
struct BitWriter {
    Bytes data;
    U fill=0;
    void put(U value,U n) {
        while(n) {
            if(!fill) data.push_back(0);
            U step=op::min(n,8-fill);
            data.back()|=Byte((value&((1u<<step)-1))<<fill);
            fill=(fill+step)%8;
            value>>=step; n-=step;
        }
    }
};
struct BitReader {
    Reader& src;
    U word=0,left=0;
    U get(U n) {
        while(left<n) { word|=src.get()<<left; left+=8; }
        U x=word&((1u<<n)-1);
        word>>=n; left-=n; return x;
    }
};

// Encode the magnitude of each of the three command fields separately.
// These alphabets are small even for long-distance references.
Bytes split(const Bytes& commands,const Bytes& literals) {
    Reader src{commands.data(),commands.size()};
    op::array<Bytes,3> columns;
    BitWriter bits;
    while(src.left) for(auto& col:columns) {
        U x=length(src)+1,k=0;
        for(U temp=x;temp>1;temp>>=1) ++k;
        col.push_back(Byte(k));
        bits.put(x,k);
    }
    Bytes b;
    append(b,U(columns[0].size()),2); append(b,U(literals.size()),2);
    for(auto& col:columns) {
        Bytes stream=pack(col,true);
        b.insert(b.end(),stream.begin(),stream.end());
    }
    b.insert(b.end(),literals.begin(),literals.end());
    b.insert(b.end(),bits.data.begin(),bits.data.end());
    return b;
}
Bytes dictionary(const Bytes& b,bool fast,U& method) {
    const U n=U(b.size());
    op::vector<int> head(16384,-1),link(n);
    Bytes cmd,lit;
    auto insert=[&](U i) {
        U h=(load(b.data()+i)*2654435761u)>>18;
        link[i]=head[h]; head[h]=int(i);
    };
    U from=0,prev=0;
    for(U i=0;i+4<=n;) {
        insert(i);
        U best=0,dist=0,tries=fast?1:12;
        for(int j=link[i];j>=0 && tries--;j=link[j]) {
            if(load(b.data()+j)!=load(b.data()+i)) continue;
            U k=4;
            while(i+k<n && b[j+k]==b[i+k]) ++k;
            if(k>best) { best=k; dist=i-U(j); }
            if(best>=128 || i+best==n) break;
        }
        if(best<4) { ++i; continue; }
        length(cmd,i-from); length(cmd,best-4);
        length(cmd,dist==prev?0:dist); prev=dist;
        lit.insert(lit.end(),b.begin()+from,b.begin()+i);
        for(U k=1;k<best && i+k+4<=n;k++) insert(i+k);
        i+=best; from=i;
    }
    lit.insert(lit.end(),b.begin()+from,b.end());
    if(cmd.empty()) return {};
    Bytes out;
    append(out,U(cmd.size())); append(out,U(lit.size()));
    auto commands=pack(cmd,!fast),literals=pack(lit,!fast);
    out.insert(out.end(),commands.begin(),commands.end());
    out.insert(out.end(),literals.begin(),literals.end());
    method=2;
    if(!fast && cmd.size()>=64 && literals.size()<=65535) {
        Bytes alt=split(cmd,literals);
        if(alt.size()<out.size()) { method=4; return alt; }
    }
    return out;
}
Bytes expand(Reader& r,U n,bool packed) {
    Bytes commands,literals;
    if(packed) {
        U num=r.get(2),size=r.get(2);
        require(num && num<=n/4 && size<=r.left);
        op::array<Bytes,3> cols;
        for(auto& col:cols) col=unpack(r,num);
        // Literal length in the packed header is the *encoded* byte count.
        require(size<=r.left);
        Reader lit{r.take(size),size};
        BitReader bits{r};
        U matched=0;
        for(U i=0;i<num;i++) for(U j=0;j<3;j++) {
            U k=cols[j][i];
            require(k<=15);
            U value=(1u<<k)+bits.get(k)-1;
            if(j==1) matched+=value+4;
            length(commands,value);
        }
        require(!bits.word && matched<=n);
        literals=unpack(lit,n-matched);
        require(!lit.left);
    } else {
        U nc=r.get(4),nl=r.get(4);
        require(nc && nc<=3*n && nl<=n);
        commands=unpack(r,nc);
        literals=unpack(r,nl);
    }
    Reader c{commands.data(),commands.size()};
    U nl=U(literals.size());
    U cursor=0,last=0;
    Bytes b; b.reserve(n);
    auto copy=[&](U k) {
        require(k<=nl-cursor && k<=n-b.size());
        b.insert(b.end(),literals.begin()+cursor,literals.begin()+cursor+k);
        cursor+=k;
    };
    while(c.left) {
        copy(length(c));
        U count=length(c)+4,d=length(c);
        if(d) last=d;
        require(last && last<=b.size() && count<=n-b.size());
        for(U j=0;j<count;j++) b.push_back(b[b.size()-last]);
    }
    copy(nl-cursor);
    require(b.size()==n);
    return b;
}

// Signed Rice codes for short motion streams; skip all-zero channels.
// A quotient of 15 switches to a full 16-bit residual.
Bytes rice(const Bytes& planes) {
    U count=U(planes.size()/12);
    BitWriter bits;
    for(U col=0;col<12;col+=2) {
        op::vector<U> v(count);
        U combined=0;
        for(U i=0;i<count;i++) {
            U x=planes[col*count+i]+256u*planes[(col+1)*count+i];
            v[i]=((x<<1)^(0u-(x>>15)))&65535u;
            combined|=v[i];
        }
        if(!combined) { bits.put(15,4); continue; }
        U best=~0u,shift=0;
        for(U k=0;k<15;k++) {
            U cost=0;
            for(U z:v) cost+=(z>>k)>=15?31:(z>>k)+1+k;
            if(cost<best) { best=cost; shift=k; }
        }
        bits.put(shift,4);
        for(U z:v) {
            U q=z>>shift;
            if(q>=15) { bits.put(0,15); bits.put(z,16); }
            else { bits.put(1u<<q,q+1); bits.put(z,shift); }
        }
    }
    return bits.data;
}
Bytes unrice(Reader& r,U n) {
    require(n%12==0);
    BitReader bits{r};
    Bytes planes(n);
    U count=n/12;
    for(U col=0;col<12;col+=2) {
        U k=bits.get(4);
        if(k==15) continue;
        for(U i=0;i<count;i++) {
            U q=0;
            while(q<15 && !bits.get(1)) ++q;
            U z=q==15?bits.get(16):(q<<k)|bits.get(k);
            require(z<=65535);
            U x=(z>>1)^(0u-(z&1));
            planes[col*count+i]=Byte(x);
            planes[(col+1)*count+i]=Byte(x>>8);
        }
    }
    require(!bits.word);
    return planes;
}

// Fixed-width numerical deltas, or the six-field Edge motion predictor.
// Store little-endian residuals in byte planes. Tail bytes stay literal.
int sign16(U x) { return int(x&32767)-int(x&32768); }
Bytes predict(const Bytes& src,U kind,bool inverse) {
    U stride=kind==3?12:kind==4?2:kind==5?4:1;
    U width=kind==3?2:stride, count=U(src.size())/stride;
    require(kind>=1 && kind<=5 && (kind!=3 || count*12==src.size()));
    Bytes dst=src;
    const Bytes& plain=inverse?dst:src;
    for(U i=0;i<count;i++) for(U j=0;j<stride;j+=width) {
        U col=kind==3?(j==2?4:j==4?2:j):j;
        U at=i*stride+col;
        U p=i?load(plain.data()+at-stride,width):0;
        if(i && kind==3) {
            if(col==0) p+=100;
            if(col==2) {
                int a=sign16(load(plain.data()+at+2,2)),b=sign16(load(plain.data()+at-10,2));
                int v=3*a-b;
                p+=U((v+(v<0?-10:10))/20);
            }
        }
        if(inverse) {
            U d=0;
            for(U k=0;k<width;k++) d|=U(src[(col+k)*count+i])<<(8*k);
            U x=kind==2?d^p:p+d;
            for(U k=0;k<width;k++) dst[at+k]=Byte(x>>(8*k));
        } else {
            U x=load(src.data()+at,width),d=kind==2?x^p:x-p;
            for(U k=0;k<width;k++) dst[(col+k)*count+i]=Byte(d>>(8*k));
        }
    }
    return dst;
}

// CAN: transpose event and frame metadata, then stably group payload
// residuals by a bounded hash. Collisions affect size only.
Bytes can(const Bytes& src,bool inverse) {
    require(src.size()>=9);
    U ne=load(src.data()),nf=load(src.data()+4),w=src[8];
    require(w && w<=64 && 9+uint64_t(ne)*13+uint64_t(nf)*(8+w)==src.size());
    Bytes dst(src);
    const Bytes& plain=inverse?dst:src;
    U start=9+13*ne;
    auto transpose=[&](U off,U n,U stride,U columns) {
        for(U j=0;j<columns;j++) {
            Byte prev=0;
            for(U i=0;i<n;i++) {
                U a=off+i*stride+j,b=off+j*n+i;
                if(inverse) dst[a]=Byte(prev+src[b]);
                else dst[b]=Byte(src[a]-prev);
                prev=plain[a];
            }
        }
    };
    transpose(9,ne,13,13); transpose(start,nf,8+w,6);
    constexpr U N=4096;
    op::vector<U> freq(N),offset(N),index(N);
    auto bucket=[&](U i) {
        const Byte* key=plain.data()+start+i*(8+w);
        return ((load(key)^(load(key+4,2)*2246822519u))*2654435761u)>>20;
    };
    for(U i=0;i<nf;i++) ++freq[bucket(i)];
    offset[0]=start+nf*6;
    for(U j=1;j<N;j++) offset[j]=offset[j-1]+freq[j-1]*(w+2);
    Bytes prev(N*(w+2));
    for(U i=0;i<nf;i++) {
        U h=bucket(i),pos=offset[h]+index[h]++;
        for(U j=0;j<w+2;j++) {
            U a=start+i*(8+w)+6+j,b=pos+j*freq[h];
            Byte& last=prev[h*(w+2)+j];
            if(inverse) dst[a]=src[b]^last;
            else dst[b]=src[a]^last;
            last=plain[a];
        }
    }
    return dst;
}

// Bitwise BF16: jointly code the exponent and the highest 3 mantissa bits.
// Preserve exceptional exponents verbatim via a reserved escape symbol.
Bytes weights(const Bytes& src) {
    const U n=U(src.size()/2);
    Bytes symbols(n),extra,tail((5*n+7)/8);
    U pending=0,bits=0,cursor=0;
    for(U i=0;i<n;i++) {
        U x=load(src.data()+2*i,2);
        U key=(x>>4)&2047;
        if(key>=104*8 && key<104*8+255) symbols[i]=Byte(key-104*8);
        else { symbols[i]=255; append(extra,key,2); }
        pending|=((x&15)|((x>>11)&16))<<bits;
        bits+=5;
        if(bits>=8) { tail[cursor++]=Byte(pending); pending>>=8; bits-=8; }
    }
    if(bits) tail[cursor]=Byte(pending);
    Bytes b=pack(symbols,true);
    b.reserve(b.size()+extra.size()+tail.size());
    b.insert(b.end(),extra.begin(),extra.end());
    b.insert(b.end(),tail.begin(),tail.end());
    return b;
}
Bytes unweights(Reader& r,U size) {
    require(!(size&1));
    auto symbols=unpack(r,size/2);
    U escapes=U(op::count(symbols.begin(),symbols.end(),255));
    Reader extra{r.take(2*escapes),2*escapes};
    BitReader tail{r};
    Bytes b(size);
    U at=0;
    for(U sym:symbols) {
        U key=sym==255?extra.get(2):104*8+sym;
        require(key<2048);
        U x=tail.get(5);
        b[at++]=Byte((key<<4)|(x&15));
        b[at++]=Byte((key>>4)|((x&16)<<3));
    }
    require(!tail.word);
    return b;
}
constexpr U WBLOCK=1u<<20;
// Order-blended binary context model, reset at each large block.
// Each successive context refines the shorter context's probability.
// Fixed-point logistic curve. The recurrence approximates exp(1/32).
// Both directions use the same integers; no platform math library.
struct Curve {
    int stretch[4096]{};
    U probability[513]{};
    constexpr Curve() {
        uint64_t odds=65536;
        for(int i=0;i<=256;i++) {
            U p=U((4096*odds+(odds+65536)/2)/(odds+65536));
            probability[256+i]=p;
            probability[256-i]=4096-p;
            odds=(odds*33808+16384)/32768;
        }
        int k=0;
        for(U p=0;p<4096;p++) {
            while(k<512 && probability[k]+probability[k+1]<2*p) ++k;
            stretch[p]=k-256;
        }
    }
};
constexpr Curve curve{};
// For nonempty states the numerator is below 2^23 and denominator below
// 2^12. Rounding the reciprocal up at bit 35 keeps the error below 1/d.
// The smallest denominator is 9, so the reciprocal always fits in 32 bits.
struct StateInfo { U reciprocal; int stretch; };
struct StateTables {
    StateInfo info[65536];
    uint16_t next[2][65536];
    StateTables() {
        for(U s=0;s<65536;s++) {
            U a=s&255,b=s>>8,prior=(a && b)?4:1;
            U d=4*(a+b+prior)+1;
            info[s]={s?U(((uint64_t(1)<<35)+d-1)/d):0,
                     s?curve.stretch[(8192*b+2048)/(2*(a+b)+1)]:0};
            for(U bit=0;bit<2;bit++) {
                U v=bit?b:a,other=bit?a:b;
                if(v==255) {v=128;other>>=1;}
                if(other>5) other=3+other/2;
                next[bit][s]=uint16_t(bit?((v+1)<<8)|other:v+1+(other<<8));
            }
        }
    }
};
const StateTables states;
template<bool reading,bool mix=false,U shift=11,U historyBits=18>
Bytes context(const Bytes& src,U n) {
    struct Counts { uint16_t state,key; };
    constexpr U maskShift=mix?shift:12;
    op::vector<Counts> table(65792+(1u<<(32-maskShift)));
    constexpr int features=12; // padded for four-lane weight updates
    op::vector<int> weights(mix?features*(8+256+256):0);
    Bytes out;
    out.reserve(n);
    Reader input{src.data(),src.size()};
    U lo=0,hi=~0u,code=0;
    if(reading) for(int i=0;i<4;i++) code=(code<<8)|input.get();
    uint64_t history=0;
    op::vector<U> last(1u<<historyBits);
    U pos=0,run=0;
    for(U i=0;i<n;i++) {
#if defined(TERRA_NATIVE) && defined(D2_POLICY)
        if(!(i&8191)) op::checkpoint();
#endif
        U h=U(history),longer=h^(U(history>>32)*0x9e3779b1u);
        U slot=(longer*2654435761u)>>(32-historyBits);
        if(!run && last[slot]) { pos=last[slot]; run=1; }
        last[slot]=i;
        const Bytes& plain=reading?out:src;
        U guess=run?plain[pos]:0;
        bool matching=run!=0;
        U bases[]={0,256+((h&255)<<8), (h&65535)*0x51ed270bu,
                   (h&0xffffff)*0x85ebca6bu,h*0xc2b2ae35u,longer*0x27d4eb2du,
                   ((h>>8)&255)*0x85ebca77u,((h>>24)&255)*0x165667b1u};
        for(U j=2;j<(mix?8u:6u);j++) bases[j]^=j*2246822519u;
        U node=1;
        for(int k=7;k>=0;k--) {
            U p=2048;
            Counts* rows[mix?8:6];
            int x[features];
            int* w[3];
            const U path=node*2654435761u;
            for(U j=0;j<(mix?8u:6u);j++) {
                U hash=bases[j]^path;
                rows[j]=table.data()+(j<2?bases[j]+node:65792+(hash>>maskShift));
            }
            // Keep key replacement and updates in index order: collisions
            // within a bit are part of the existing format.
            for(U j=0;j<(mix?8u:6u);j++) {
                Counts& c=*rows[j];
                if(j>=2) {
                    uint16_t key=uint16_t(bases[j]^path);
                    c.state=c.key==key?c.state:0;
                    c.key=key;
                }
                U s=c.state;
                auto& meta=states.info[s];
                if(j<6 && s) {
                    U scale=((s&255) && (s>>8))?16:4;
                    U num=((s>>8)<<14)+scale*p+2048;
                    p=U((uint64_t(num)*meta.reciprocal)>>35);
                }
                if constexpr(mix) x[j]=meta.stretch;
            }
            if constexpr(mix) {
                x[8]=curve.stretch[p];
                x[9]=matching?(((guess>>k)&1)?1:-1)*int(48+op::min(run*4,192u)):0;
                x[10]=32;
                x[11]=0;
                w[0]=weights.data()+features*k;
                w[1]=weights.data()+features*(8+(h&255));
                w[2]=weights.data()+features*(264+node);
                int score=x[8]*1024;
                for(int j=0;j<features;j++) score+=x[j]*(w[0][j]+w[1][j]+w[2][j]);
                p=curve.probability[256+op::clamp(score/1024,-256,256)];
            } else if(matching) {
                U strength=op::min(run,64u);
                U expected=(guess>>k)&1;
                p=(4*p+strength*4096*expected)/(4+strength);
            }
            p=op::clamp(p,1u,4095u);
            U cut=lo+U((uint64_t(hi-lo)*p)>>12);
            U bit=reading?code<=cut:(src[i]>>k)&1u;
            if constexpr(mix) {
                int error=int(bit*4096)-int(p);
                // Three disjoint banks. Clip after applying the same rounded
                // increment as TH04, including truncation towards zero.
                int* __restrict a=w[0];
                int* __restrict b=w[1];
                int* __restrict d=w[2];
                for(int j=0;j<features;j++) {
                    int update=(error*x[j])/16384;
                    a[j]=op::clamp(a[j]+update/2,-3072,3072);
                    b[j]=op::clamp(b[j]+update,-3072,3072);
                    d[j]=op::clamp(d[j]+update,-3072,3072);
                }
            }
            if(bit!=((guess>>k)&1u)) matching=false;
            if(bit) hi=cut; else lo=cut+1;
            while((lo>>24)==(hi>>24)) {
                if(reading) code=(code<<8)|input.get();
                else out.push_back(Byte(lo>>24));
                lo<<=8; hi=(hi<<8)|255;
            }
            for(auto c:rows) c->state=states.next[bit][c->state];
            node=node*2+bit;
        }
        history=(history<<8)|Byte(node);
        if(matching) { ++run; ++pos; } else run=0;
        if(reading) out.push_back(Byte(node));
    }
    if(reading) require(!input.left && code==lo);
    else for(int j=3;j>=0;j--) out.push_back(Byte(lo>>(8*j)));
    return out;
}
// Immutable v1 catalogue: bit 0 changes the reset, bit 1 the prediction
// table, bit 2 the match history. Legacy TH04 always uses index zero.
template<bool reading>
Bytes profileMix(const Bytes& src,U n,U index) {
    switch(index>>1) {
    case 0:return context<reading,true>(src,n);
    case 1:return context<reading,true,10,18>(src,n);
    case 2:return context<reading,true,11,20>(src,n);
    default:require(index<8);return context<reading,true,10,20>(src,n);
    }
}
void block(Bytes& out,const Bytes& src,U mode,U index=0) {
    Bytes best=src;
    U filter=0,coder=0;
    auto trial=[&](const Bytes& b,U transform) {
        auto consider=[&](Bytes candidate,U method) {
            if(!candidate.empty() && candidate.size()<best.size()) {
                best=op::move(candidate); filter=transform; coder=method;
            }
        };
        if(mode!=TH_FAST) consider(pack(b,true),1);
        if(transform==3) consider(rice(b),3);
        if(b.size()>=16) {
            U method=2;
            auto candidate=dictionary(b,mode==TH_FAST,method);
            consider(op::move(candidate),method);
        }
    };
    if(mode==TH_MAX || mode==TH_MIX) {
        auto candidate=context<false>(src,U(src.size()));
        if(candidate.size()<best.size()) { best=op::move(candidate); coder=6; }
        if(mode==TH_MIX) {
            auto mixed=profileMix<false>(src,U(src.size()),index);
            if(mixed.size()<best.size()) { best=op::move(mixed); coder=8; }
        }
        Bytes fallback;
        for(size_t i=0;i<src.size();i+=BLOCK)
            block(fallback,Bytes(src.begin()+i,src.begin()+op::min(i+BLOCK,src.size())),TH_AUTO);
        if(fallback.size()<best.size()) { best=op::move(fallback); coder=7; }
    } else if(mode==TH_BF16) {
        auto candidate=weights(src);
        if(candidate.size()<best.size()) { best=op::move(candidate); coder=5; }
    } else trial(src,0);
    if(mode==TH_MOTION) trial(predict(src,3,false),3);
    if(mode==TH_AUTO && src.size()>=32) {
        constexpr U filters[]={1,2,4,5};
        for(U f:filters) trial(predict(src,f,false),f);
    }
    out.push_back(Byte(filter)); out.push_back(Byte(coder));
    append(out,U(best.size()));
    out.insert(out.end(),best.begin(),best.end());
}
}
#if defined(TERRA_NATIVE) && defined(D2_POLICY)
// Internal payloads only. The enclosing D2 v1 frame owns lengths, ID and CRC.
namespace terra_native {
unsigned checksum(const Byte* p,size_t n) { return crc32(p,n); }
void mixWrite(Bytes& dst,const Byte* src,size_t n,unsigned index) {
    require(index<8 && n && n<=LIMIT);
    size_t step=(index&1)?4*WBLOCK:WBLOCK;
    dst.reserve(n+6*((n+step-1)/step));
    for(size_t i=0;i<n;i+=step)
        block(dst,Bytes(src+i,src+op::min(n,i+step)),TH_MIX,index);
}
void mixRead(const Byte* src,size_t n,Byte* dst,size_t size,unsigned index) {
    require(index<8 && size && size<=LIMIT);
    U step=(index&1)?4*WBLOCK:WBLOCK;
    Reader r{src,n};
    for(U i=0;i<size;i+=step) {
        U count=op::min(step,U(size)-i);
        require(!r.get());
        U coder=r.get(),len=r.get(4);
        require(len && len<=count);
        auto a=r.take(len);
        if(!coder) {
            require(len==count);
            op::memcpy(dst+i,a,len);
        } else if(coder==7) {
            Bytes nested=prefix('T','H','0','1',0);
            append(nested,count);
            nested.insert(nested.end(),a,a+len);
            append(nested,crc32(nested.data(),nested.size()));
            require(th_decode(nested.data(),nested.size(),dst+i,count)==count);
        } else {
            require(coder==6 || coder==8);
            Bytes data(a,a+len);
            auto b=coder==6?context<true>(data,count):profileMix<true>(data,count,index);
            op::memcpy(dst+i,b.data(),count);
        }
    }
    require(!r.left);
}
}
#endif
extern "C" size_t th_bound(size_t n) {
    return n>LIMIT?0:13+n+6*((n+BLOCK-1)/BLOCK);
}
extern "C" int64_t th_encode(const Byte* src,size_t n,Byte* dst,size_t cap,unsigned mode) {
    try {
        require(mode<=TH_MIX && n<=LIMIT && (src || !n) && dst);
        require(mode!=TH_BF16 || !(n&1));
        require(mode!=TH_MOTION || n%12==0);
        Bytes frame=prefix('T','H','0',mode==TH_MIX?'4':mode==TH_MAX?'3':mode==TH_BF16?'2':'1',mode==TH_CAN);
        frame.reserve(th_bound(n));
        append(frame,U(n));
        Bytes temp;
        if(mode==TH_CAN) {
            require(n>=9);
            temp=can(Bytes(src,src+n),false);
            src=temp.data();
        }
        size_t step=mode>=TH_BF16?WBLOCK:BLOCK;
        for(size_t i=0;i<n;i+=step)
            block(frame,Bytes(src+i,src+op::min(n,i+step)),mode);
        append(frame,crc32(frame.data(),frame.size()));
        require(frame.size()<=cap);
        op::memcpy(dst,frame.data(),frame.size());
        return int64_t(frame.size());
    } catch(...) { return -1; }
}
extern "C" int64_t th_decode(const Byte* src,size_t n,Byte* dst,size_t cap) {
    try {
        require(src && n>=13 && n<=th_bound(LIMIT) && !op::memcmp(src,"TH0",3));
        require(src[3]>='1' && src[3]<='4');
        bool bf=src[3]=='2';
        bool maximum=src[3]>='3';
        require(crc32(src,n-4)==load(src+n-4));
        Reader r{src+4,n-8};
        U profile=r.get(),size=r.get(4);
        require(profile<=1 && size<=LIMIT && size<=cap && (dst || !size));
        require(!bf || (!profile && !(size&1)));
        require(!maximum || !profile);
        U step=bf || maximum?WBLOCK:BLOCK;
        for(U i=0;i<size;i+=step) {
            U count=op::min<U>(step,size-i),filter=r.get(),coder=r.get(),len=r.get(4);
            require(len && len<=count);
            if(maximum) require(!filter && (!coder || coder==6 || coder==7 || (src[3]=='4' && coder==8)));
            else require(bf?(!filter && (!coder || coder==5)):(coder<=4 && filter<=5));
            Reader in{r.take(len),len};
            Bytes b;
            if(!coder) {
                require(!filter && len==count);
                auto a=in.take(count); b.assign(a,a+count);
            } else if(coder==6 || coder==8) {
                auto a=in.take(len);
                if(coder==8) b=context<true,true>(Bytes(a,a+len),count);
                else b=context<true>(Bytes(a,a+len),count);
            } else if(coder==7) {
                auto a=in.take(len);
                Bytes nested=prefix('T','H','0','1',0);
                append(nested,count);
                nested.insert(nested.end(),a,a+len);
                append(nested,crc32(nested.data(),nested.size()));
                b.resize(count);
                require(th_decode(nested.data(),nested.size(),b.data(),count)==count);
            } else if(coder==5) b=unweights(in,count);
            else if(coder==3) {
                require(filter==3);
                b=unrice(in,count);
            } else b=coder==1?unpack(in,count):expand(in,count,coder==4);
            require(!in.left);
            if(filter) b=predict(b,filter,true);
            op::memcpy(dst+i,b.data(),count);
        }
        require(!r.left);
        if(profile) {
            require(size>=9);
            auto b=can(Bytes(dst,dst+size),true);
            op::memcpy(dst,b.data(),size);
        }
        return size;
    } catch(...) { return -1; }
}

