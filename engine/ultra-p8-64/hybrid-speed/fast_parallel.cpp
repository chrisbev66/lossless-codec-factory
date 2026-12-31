#include <future>
#include <vector>
#include <fstream>
#include <iostream>
#include <cstring>
#include <cstdint>
#include <stdexcept>
#include <algorithm>
using B=uint8_t;using V=std::vector<B>;using U=uint64_t;
static void req(bool b){if(!b)throw std::runtime_error("invalid split stream");}
static V read(const char*p){std::ifstream f(p,std::ios::binary|std::ios::ate);req(bool(f));auto n=f.tellg();req(n>=0);V v((size_t)n);f.seekg(0);if(n)f.read((char*)v.data(),n);req(bool(f));return v;}
static U vi(const V&v,size_t&i){U x=0;unsigned s=0;for(;;){req(i<v.size()&&s<64);B b=v[i++];x|=U(b&127)<<s;if(!(b&128))return x;s+=7;}}
static U word(const B*p,size_t w){U v=0;for(size_t i=0;i<w;i++)v|=U(p[i])<<(i*8);return v;}
static inline void store(B*p,U v,size_t w){
#if __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
 switch(w){case 1:*p=B(v);break;case 2:memcpy(p,&v,2);break;case 4:memcpy(p,&v,4);break;case 8:memcpy(p,&v,8);break;default:for(size_t i=0;i<w;i++)p[i]=B(v>>(8*i));}
#else
 for(size_t i=0;i<w;i++)p[i]=B(v>>(8*i));
#endif
}

// Public liblzma stream-buffer decoder ABI; no allocator override.
extern "C" int lzma_stream_buffer_decode(uint64_t*,uint32_t,const void*,const uint8_t*,size_t*,size_t,uint8_t*,size_t*,size_t);
static V unpack(V&z,size_t&i,unsigned n){
 req(i+n<=z.size());V v(z.begin()+i,z.begin()+i+n);i+=n;return v;
}
static U u32(const V&z,size_t&i){req(i+4<=z.size());U x=word(z.data()+i,4);i+=4;return x;}
static V all_xz(const V&z,size_t&i){
 size_t count=u32(z,i);req(count<=64);V raw;
 for(size_t j=0;j<count;j++){
  size_t n=u32(z,i);req(n<=48ull<<20&&i<z.size()&&z[i++]==1);size_t l=u32(z,i);req(l<=z.size()-i&&n<=48ull*1024*1024-raw.size());
  size_t off=raw.size();raw.resize(off+n);uint64_t mem=1ull<<30;size_t ip=0,op=0;
  int rc=lzma_stream_buffer_decode(&mem,0,nullptr,z.data()+i,&ip,l,raw.data()+off,&op,n);
  req(rc==0&&ip==l&&op==n);i+=l;
 }
 return raw;
}
int main(int argc,char**argv){try{
 req(argc==3);V z=read(argv[1]);req(z.size()>=48&&!memcmp(z.data(),"THY1",4));
 U size=word(z.data()+4,8);size_t zz=48;
 V fields[4];struct Job {size_t group,offset,n,ip,l;};std::vector<Job> jobs;
 for(size_t group=0;group<4;group++){
   size_t count=u32(z,zz);req(count<=64);size_t total=0;
   for(size_t j=0;j<count;j++){
    size_t n=u32(z,zz);req(n>0&&n<=48ull<<20&&zz<z.size()&&z[zz++]==1);size_t l=u32(z,zz);req(l<=z.size()-zz&&n<=48ull*1024*1024-total);
    jobs.push_back({group,total,n,zz,l});total+=n;zz+=l;
   }
   fields[group].resize(total);
 }
 req(zz==z.size());std::vector<std::future<void>> fs;
 for(auto job:jobs)fs.push_back(std::async(std::launch::async,[&,job]{
   size_t ip=0,op=0;uint64_t mem=1ull<<30;
   int rc=lzma_stream_buffer_decode(&mem,0,nullptr,z.data()+job.ip,&ip,job.l,fields[job.group].data()+job.offset,&op,job.n);
   req(rc==0&&ip==job.l&&op==job.n);
 }));
 for(auto&f:fs)f.get();
 V e=std::move(fields[0]),p=std::move(fields[1]),v=std::move(fields[2]),c=std::move(fields[3]);
 req(e.size()>=3&&!memcmp(e.data(),"RE2",3));size_t i=3,ip=0,iv=0,j=0,o=0;U n=vi(e,i);req(n<=48ull<<20);V out(n);
 while(i<e.size()){
  size_t gap=vi(e,i),len=vi(e,i);req(i+2<=e.size());int t=e[i++],w=e[i++];
  req(w>0&&len>0&&!(len%w)&&(t==0||t==1||t==4)&&gap<=c.size()-j&&gap<=n-o&&len<=n-o-gap&&i+size_t(w)*(1+bool(t))<=e.size());
  if(gap)memcpy(out.data()+o,c.data()+j,gap);j+=gap;o+=gap;
  const B*pat=e.data()+i;i+=w;B*dst=out.data()+o;
  if(t==0){
   if(w==1)memset(dst,*pat,len);
   else{memcpy(dst,pat,w);size_t k=w;while(k<len){size_t copy=std::min(k,len-k);memcpy(dst+k,dst,copy);k+=copy;}}
  } else {
   req(w<=8);U a=word(pat,w),d=word(e.data()+i,w),zz=0;i+=w;size_t words=len/w,at=words;
   if(t==4){at=vi(p,ip);zz=vi(v,iv);req(at<words);}
   for(size_t k=0;k<words;k++){U val=a;if(k==at)val+=(zz>>1)^U(0-(zz&1));store(dst+k*w,val,w);a+=d;}
  }o+=len;
 }
 req(ip==p.size()&&iv==v.size()&&c.size()-j==n-o);if(n>o)memcpy(out.data()+o,c.data()+j,n-o);
 req(n==size);
 std::ofstream f(argv[2],std::ios::binary);f.write((char*)out.data(),out.size());req(bool(f));
}catch(std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
