#include <vector>
#include <fstream>
#include <iostream>
#include <cstring>
#include <cstdint>
#include <stdexcept>
#include <algorithm>
using B=uint8_t;using V=std::vector<B>;using U=uint64_t;
void req(bool p){if(!p)throw std::runtime_error("invalid record");}
V read(const char*p){std::ifstream f(p,std::ios::binary);req(bool(f));return V(std::istreambuf_iterator<char>(f),{});}
void wr(const char*p,const V&v){std::ofstream f(p,std::ios::binary);f.write((const char*)v.data(),v.size());req(bool(f));}
U word(const B*p,int w){U x=0;memcpy(&x,p,w);return x;}
void wordput(V&v,U x,int w){for(int i=0;i<w;++i)v.push_back(x>>(8*i));}
void vi(V&v,U x){while(x>=128){v.push_back(B(x)|128);x>>=7;}v.push_back(x);}
U getvi(const V&v,size_t&i){U x=0;int s=0;for(;;){req(i<v.size()&&s<64);B c=v[i++];x|=U(c&127)<<s;if(!(c&128))return x;s+=7;}}
int vis(U x){int n=1;while(x>=128){x>>=7;n++;}return n;}
struct R {size_t n=0;int w=0,t=0;U delta=0,acc=0;long score=0;size_t at=0;U zz=0;};
void choose(R& r,size_t len,int type,int w,U delta,U acc,size_t gap) {
  long cost=vis(gap)+vis(len)+2+w*(type==0?1:type==1?2:3);
  long gain=long(len)-cost; if(gain>r.score)r={len,w,type,delta,acc,gain};
}
int main(int argc,char**argv){try{
 req(argc==6||argc==7||argc==8);unsigned families=argc>=7?atoi(argv[6]):7;bool near=argc==8&&atoi(argv[7]);auto src=read(argv[2]);V e,c;size_t n=src.size(),last=0;unsigned recs=0;U types[5]={};
 if(std::string(argv[1])=="enc"){
  e.insert(e.end(),{'R','E',B(near?'2':'1')});vi(e,n);int maxw=atoi(argv[5]);req(maxw>=1&&maxw<=64);
  for(size_t i=0;i+4<n;){
   R r;size_t rem=n-i,gap=i-last;const B*p=src.data()+i;
   for(int w=1;w<=maxw&&size_t(2*w)<=rem;w++){
    if((families&1)&&memcmp(p,p+w,w)==0){
      size_t j=2*w;while(j+w<=rem && memcmp(p,p+j,w)==0)j+=w;
      choose(r,j,0,w,0,0,gap);
    }
    if(w>8||(w&(w-1))||rem<size_t(4*w))continue;
    U mask=w==8?~U(0):((U(1)<<(8*w))-1);
    U a=word(p,w),b=word(p+w,w),d=(b-a)&mask;
    U q=word(p+2*w,w),ac=(q-b-d)&mask;
    if((families&2)&&d&&!ac){
      size_t j=3*w;U v=q;while(j+w<=rem && word(p+j,w)==((v+d)&mask)){v=(v+d)&mask;j+=w;}
      choose(r,j,1,w,d,0,gap);
    }
    if((families&4)&&ac && ((word(p+3*w,w)-q-d-2*ac)&mask)==0){
      size_t j=4*w;U v=word(p+3*w,w),dv=(d+2*ac)&mask;
      while(j+w<=rem){dv=(dv+ac)&mask;v=(v+dv)&mask;if(word(p+j,w)!=v)break;j+=w;}
      choose(r,j,2,w,d,ac,gap);
    }
   }
   if(near&&r.t==1&&r.n>=4*r.w&&r.n<rem){
    auto ex=r;U mask=r.w==8?~U(0):((U(1)<<(8*r.w))-1);
    size_t first=r.n/r.w,stop=std::min(rem/r.w,first+1024);bool found=false;size_t at=0;U zz=0;
    for(size_t k=first;k<stop;k++){
     U want=(word(p,ex.w)+k*ex.delta)&mask,value=word(p+k*ex.w,ex.w);
     if(want!=value){
      if(found)break;found=true;at=k;U d=(value-want)&mask;
      if(ex.w<8&&(d&(U(1)<<(8*ex.w-1))))d|=~mask;zz=(d<<1)^U(0-(d>>63));continue;
     }
     if(!found||k-at<4||k+1<16)continue;
     size_t bytes=(k+1)*ex.w;long cost=vis(gap)+vis(bytes)+2+2*ex.w+1+vis(at)+vis(zz);
     if(long(bytes)-cost>r.score){r=ex;r.n=bytes;r.t=4;r.score=long(bytes)-cost;r.at=at;r.zz=zz;}
    }
   }
   if(r.score>0){
    c.insert(c.end(),src.begin()+last,src.begin()+i);vi(e,gap);vi(e,r.n);e.push_back(r.t);e.push_back(r.w);
    e.insert(e.end(),p,p+r.w);if(r.t)wordput(e,r.delta,r.w);if(r.t==2)wordput(e,r.acc,r.w);if(r.t==4){vi(e,1);vi(e,r.at);vi(e,r.zz);}
    i+=r.n;last=i;++recs;types[r.t]++;
   }else ++i;
  }
  c.insert(c.end(),src.begin()+last,src.end());wr(argv[3],e);wr(argv[4],c);
  std::cout<<n<<" expr="<<e.size()<<" corr="<<c.size()<<" records="<<recs<<" repeat="<<types[0]<<" linear="<<types[1]<<" quadratic="<<types[2]<<"\n";
 } else {
  e=std::move(src);c=read(argv[3]);V dst;req(e.size()>=3&&(!memcmp(e.data(),"RE1",3)||!memcmp(e.data(),"RE2",3)));size_t i=3,j=0;U size=getvi(e,i);dst.reserve(size);
  while(i<e.size()){
   size_t gap=getvi(e,i),len=getvi(e,i);req(i+2<=e.size());int t=e[i++],w=e[i++];req(w>0&&len%w==0&&(t<=2||t==4)&&j+gap<=c.size()&&dst.size()+gap+len<=size&&i+w*(t==4?2:t+1)<=e.size());
   dst.insert(dst.end(),c.begin()+j,c.begin()+j+gap);j+=gap;
   const B*p=e.data()+i;i+=w;
   if(t==0){for(size_t k=0;k<len;k+=w)dst.insert(dst.end(),p,p+w);}
   else {req(w<=8);U a=word(p,w),d=word(e.data()+i,w),ac=0;i+=w;if(t==2){ac=word(e.data()+i,w);i+=w;}size_t at=len/w;U zz=0;if(t==4){req(getvi(e,i)==1);at=getvi(e,i);zz=getvi(e,i);req(at<len/w);}for(size_t k=0;k<len;k+=w){U v=a;if(k/w==at)v+=(zz>>1)^U(0-(zz&1));wordput(dst,v,w);a+=d;d+=ac;}}
  }
  dst.insert(dst.end(),c.begin()+j,c.end());req(dst.size()==size);wr(argv[4],dst);
 }
 }catch(std::exception&e){std::cerr<<e.what()<<"\n";return 1;}
}
