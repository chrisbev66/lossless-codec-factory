// Lossless structured JSON archive prototype. Independent blocks; exact source bytes.
// Recipe is frozen after training. No external dictionaries; raw fallback.
#include <zstd.h>
#include <cstdint>
#include <vector>
#include <string>
#include <string_view>
#include <unordered_map>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <cstring>
#include <algorithm>
#include <limits>
extern "C" int LZ4_compress_default(const char*,char*,int,int);
extern "C" int LZ4_decompress_safe(const char*,char*,int,int);
extern "C" int LZ4_compressBound(int);
using B=std::vector<unsigned char>;
void put(B& x,uint64_t n,int k){for(int i=0;i<k;i++)x.push_back(n>>(8*i));}
uint64_t get(const B& x,size_t& p,int k){if(p+k>x.size())throw std::runtime_error("truncated header");uint64_t n=0;for(int i=0;i<k;i++)n|=uint64_t(x[p++])<<(8*i);return n;}
void var(B& x,uint64_t n){while(n>=128){x.push_back((n&127)|128);n>>=7;}x.push_back(n);}
uint64_t unvar(const B& x,size_t& p){uint64_t n=0;for(int s=0;s<64;s+=7){auto b=get(x,p,1);n|=(b&127)<<s;if(!(b&128))return n;}throw std::runtime_error("invalid varint");}
void append(B& x,const unsigned char* p,size_t n){x.insert(x.end(),p,p+n);}
B load(const char* p){std::ifstream f(p,std::ios::binary|std::ios::ate);if(!f)throw std::runtime_error("open input");auto n=f.tellg();if(n<0)throw std::runtime_error("size");B x((size_t)n);f.seekg(0);f.read((char*)x.data(),x.size());if(!f&&x.size())throw std::runtime_error("read");return x;}
void write(const char* p,const B& x){std::ofstream f(p,std::ios::binary);f.write((char*)x.data(),x.size());if(!f)throw std::runtime_error("write");}
B pack(const B& x,int level){
 if(level==0)return x;
 if(x.size()>INT32_MAX)throw std::runtime_error("too large");
 if(level<0){B y(LZ4_compressBound(x.size()));int n=LZ4_compress_default((const char*)x.data(),(char*)y.data(),x.size(),y.size());if(n<=0)throw std::runtime_error("lz4 encode");y.resize(n);return y;}
 B y(ZSTD_compressBound(x.size()));auto n=ZSTD_compress(y.data(),y.size(),x.data(),x.size(),level);if(ZSTD_isError(n))throw std::runtime_error(ZSTD_getErrorName(n));y.resize(n);return y;
}
B unpack(const unsigned char* p,size_t k,size_t n,int level){
 B x(n);if(level==0){if(k!=n)throw std::runtime_error("raw length");memcpy(x.data(),p,n);}
 else if(level<0){if(LZ4_decompress_safe((const char*)p,(char*)x.data(),k,n)!=(int)n)throw std::runtime_error("lz4 decode");}
 else{auto r=ZSTD_decompress(x.data(),n,p,k);if(ZSTD_isError(r)||r!=n)throw std::runtime_error("zstd decode");}return x;
}
// Each stream stores codec, original length, encoded length and payload.
void stream(B& y,const B& x,int level){auto c=pack(x,level);if(c.size()>=x.size()){c=x;level=0;}put(y,(uint8_t)(int8_t)level,1);put(y,x.size(),4);put(y,c.size(),4);append(y,c.data(),c.size());}
B unstream(const B& x,size_t& p){int l=(int8_t)get(x,p,1);auto n=get(x,p,4),k=get(x,p,4);if(p+k>x.size())throw std::runtime_error("truncated stream");auto y=unpack(x.data()+p,k,n,l);p+=k;return y;}
bool ws(unsigned char c){return c==' '||c=='\t'||c=='\r'||c=='\n';}
bool num(unsigned char c){return c>='0'&&c<='9';}
bool numtail(unsigned char c){return num(c)||c=='-'||c=='+'||c=='.'||c=='e'||c=='E';}
// Token skeleton retains punctuation, whitespace and exact key text.
// Selected string/number tokens moved into lanes, marker stores lane+length.
// Transform is reversible on arbitrary bytes without JSON normalization;
// reserved marker input uses direct-compression fallback.
B transformed(const B& x,int mode,int level){
 if(std::find(x.begin(),x.end(),1)!=x.end())return {};
 B skeleton;std::vector<B> lanes(2);std::unordered_map<std::string_view,int> keys;int key=-1;size_t n=x.size(),i=0;
 auto lane=[&](bool numeric){if(mode==1||key<0)return numeric?1:0;return 2+2*key+(numeric?1:0);};
 auto token=[&](size_t a,size_t b,bool numeric){int l=lane(numeric);if((int)lanes.size()<=l)lanes.resize(l+1);append(lanes[l],x.data()+a,b-a);skeleton.push_back(1);var(skeleton,l);var(skeleton,b-a);};
 while(i<n){
  auto c=x[i];
  if(c=='"'){
   size_t a=i++,b=i;bool closed=false;
   while(i<n){if(x[i]=='\\'){i=std::min(n,i+2);continue;}if(x[i++]=='"'){closed=true;break;}}
   if(!closed){append(skeleton,x.data()+a,n-a);break;}
   b=i;size_t q=b;while(q<n&&ws(x[q]))q++;
   if(q<n&&x[q]==':'){
    append(skeleton,x.data()+a,b-a);
    if(mode==2){std::string_view k((const char*)x.data()+a,b-a);auto it=keys.find(k);if(it!=keys.end())key=it->second;else if(keys.size()<32){key=keys.size();keys.emplace(k,key);}else key=-1;}
   }else token(a,b,false);
  }else if(num(c)||(c=='-'&&i+1<n&&num(x[i+1]))){
   size_t a=i++;while(i<n&&numtail(x[i]))i++;token(a,i,true);
  }else{size_t a=i++;while(i<n&&x[i]!='"'&&!num(x[i])&&x[i]!='-')i++;append(skeleton,x.data()+a,i-a);}
 }
 B y;put(y,lanes.size(),2);stream(y,skeleton,level);for(auto&v:lanes)stream(y,v,level);return y;
}
B reconstruct(const B& payload,size_t expected){
 size_t p=0;auto n=get(payload,p,2);if(n>66)throw std::runtime_error("lane limit");auto skeleton=unstream(payload,p);std::vector<B> lanes;for(size_t i=0;i<n;i++)lanes.push_back(unstream(payload,p));if(p!=payload.size())throw std::runtime_error("payload trailing");std::vector<size_t> pos(n);B x;x.reserve(expected);
 for(size_t i=0;i<skeleton.size();){auto a=i;while(i<skeleton.size()&&skeleton[i]!=1)i++;append(x,skeleton.data()+a,i-a);if(i==skeleton.size())break;i++;auto l=unvar(skeleton,i),k=unvar(skeleton,i);if(l>=n||pos[l]+k>lanes[l].size())throw std::runtime_error("lane pointer");append(x,lanes[l].data()+pos[l],k);pos[l]+=k;}
 for(size_t i=0;i<n;i++)if(pos[i]!=lanes[i].size())throw std::runtime_error("unused lane");if(x.size()!=expected)throw std::runtime_error("restore length");return x;
}
// Common reader, one archive for SDE / ESD / DSE frozen recipes. Each block
// records selected transform; plain/raw fallback rule deterministic.
int main(int argc,char**argv){try{
 if(argc<4)throw std::runtime_error("usage encode|decode|control-encode|control-decode input output [mode level blockMiB]");
 std::string op=argv[1];auto x=load(argv[2]);B y;
 if(op=="encode"){
  if(argc!=7)throw std::runtime_error("encode args");int mode=std::stoi(argv[4]),level=std::stoi(argv[5]),mb=std::stoi(argv[6]);size_t chunk=size_t(mb)*1048576;if(!chunk||mode<0||mode>2)throw std::runtime_error("recipe");
  y={'M','J','A','1'};put(y,x.size(),8);put(y,chunk,4);put(y,(uint8_t)(int8_t)level,1);size_t counts[3]={};
  for(size_t p=0;p<x.size();p+=chunk){
   B a(x.begin()+p,x.begin()+std::min(x.size(),p+chunk)),plain;stream(plain,a,level);B best=std::move(plain);int m=0;
   if(mode){auto b=transformed(a,mode,level);if(!b.empty()&&b.size()<best.size()){best=std::move(b);m=mode;}}
   put(y,m,1);put(y,a.size(),4);put(y,best.size(),4);append(y,best.data(),best.size());counts[m]++;
  }std::cerr<<"blocks "<<counts[0]<<" "<<counts[1]<<" "<<counts[2]<<"\n";
 }else if(op=="decode"){
  size_t p=0;if(get(x,p,4)!=0x31414a4d)throw std::runtime_error("magic");auto raw=get(x,p,8),chunk=get(x,p,4);get(x,p,1);y.reserve(raw);
  while(p<x.size()){auto m=get(x,p,1),n=get(x,p,4),k=get(x,p,4);if(n>chunk||p+k>x.size())throw std::runtime_error("block length");B b(x.begin()+p,x.begin()+p+k);p+=k;B a;if(m==0){size_t q=0;a=unstream(b,q);if(q!=b.size())throw std::runtime_error("plain trailing");}else if(m<=2)a=reconstruct(b,n);else throw std::runtime_error("mode");if(a.size()!=n)throw std::runtime_error("block restore");append(y,a.data(),a.size());}
  if(y.size()!=raw)throw std::runtime_error("archive length");
 }else if(op=="control-encode"){
  if(argc!=5)throw std::runtime_error("control args");int level=std::stoi(argv[4]);auto a=pack(x,level);if(level<0){put(y,x.size(),8);append(y,a.data(),a.size());}else y=std::move(a);
 }else if(op=="control-decode"){
  if(argc!=5)throw std::runtime_error("control args");int level=std::stoi(argv[4]);if(level<0){size_t p=0;auto n=get(x,p,8);y=unpack(x.data()+p,x.size()-p,n,level);}else{auto n=ZSTD_getFrameContentSize(x.data(),x.size());if(n==ZSTD_CONTENTSIZE_ERROR||n==ZSTD_CONTENTSIZE_UNKNOWN)throw std::runtime_error("zstd frame size");y=unpack(x.data(),x.size(),n,level);}
 }else throw std::runtime_error("op");write(argv[3],y);return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}

