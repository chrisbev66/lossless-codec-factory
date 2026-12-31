#include "terra.cpp"
#include <fstream>
#include <iostream>
#include <future>
#include <iterator>
Bytes readfile(const char* p){std::ifstream f(p,std::ios::binary);require(bool(f));return Bytes(std::istreambuf_iterator<char>(f),{});}
void writefile(const char* p,const Bytes& a){std::ofstream f(p,std::ios::binary);f.write((char*)a.data(),a.size());require(bool(f));}
int main(int argc,char**argv){
 try{
 require(argc==3);auto src=readfile(argv[1]);require(src.size()>0&&src.size()<=64u<<20);
 const size_t step=4u<<20, outer=32u<<20;
 std::vector<Bytes> coded((src.size()+step-1)/step);
 for(size_t i=0;i<coded.size();i+=1){
  std::vector<std::future<Bytes>> fs;
  for(size_t j=i;j<std::min(i+1,coded.size());++j) fs.push_back(std::async(std::launch::async,[&,j]{Bytes b;size_t a=j*step;block(b,Bytes(src.begin()+a,src.begin()+std::min(a+step,src.size())),TH_MIX,7);return b;}));
  for(size_t j=0;j<fs.size();++j)coded[i+j]=fs[j].get();
 }
 Bytes frame{130,1};append(frame,src.size());append(frame,outer);frame.push_back(8);
 for(size_t i=0;i<coded.size();i+=8){
  U n=0;for(size_t j=i;j<std::min(i+8,coded.size());++j)n+=coded[j].size();
  append(frame,n);for(size_t j=i;j<std::min(i+8,coded.size());++j)frame.insert(frame.end(),coded[j].begin(),coded[j].end());
 }
 append(frame,crc32(frame.data(),frame.size()));
 writefile(argv[2],frame); std::cout<<src.size()<<" -> "<<frame.size()<<"\n"; return 0;
 }catch(std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
