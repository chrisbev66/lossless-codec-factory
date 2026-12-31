// Private research decoder: parallelize the independently reset 4 MiB P8 blocks.
// Reads the same frame as coredecode.cpp; the original decoder is unchanged.
#include "terra.cpp"
#include <algorithm>
#include <fstream>
#include <future>
#include <iostream>
#include <iterator>
#include <string>

struct Part { const Byte* data; size_t count; U length,coder; };
static Bytes decode_part(const Part& q) {
    Bytes b;
    if(!q.coder) { require(q.length==q.count); b.assign(q.data,q.data+q.length); }
    else if(q.coder==7) {
        Bytes nested=prefix('T','H','0','1',0); append(nested,q.count);
        nested.insert(nested.end(),q.data,q.data+q.length); append(nested,crc32(nested.data(),nested.size()));
        b.resize(q.count); require(th_decode(nested.data(),nested.size(),b.data(),b.size())==int64_t(q.count));
    } else {
        require(q.coder==6 || q.coder==8); Bytes d(q.data,q.data+q.length);
        b=q.coder==6?context<true>(d,q.count):profileMix<true>(d,q.count,7);
    }
    return b;
}
int main(int argc,char** argv) {
    try {
        require(argc==4); unsigned workers=std::stoul(argv[3]); require(workers>=1 && workers<=64);
        std::ifstream f(argv[1],std::ios::binary); require(bool(f));
        Bytes frame(std::istreambuf_iterator<char>(f),{});
        require(frame.size()>=19 && frame[0]==130 && frame[1]==1 && frame[10]==8);
        size_t source_len=load(frame.data()+2),outer=load(frame.data()+6),step=4u<<20;
        require(outer==(32u<<20) && source_len>0 && source_len<=(64u<<20));
        require(crc32(frame.data(),frame.size()-4)==load(frame.data()+frame.size()-4));
        Reader stream{frame.data()+11,frame.size()-15}; std::vector<Part> parts;
        for(size_t a=0;a<source_len;a+=outer) {
            U n=stream.get(4); Reader r{stream.take(n),n};
            for(size_t i=a;i<std::min(a+outer,source_len);i+=step) {
                size_t count=std::min(step,source_len-i); require(!r.get());
                U coder=r.get(),len=r.get(4); auto p=r.take(len);
                parts.push_back({p,count,len,coder});
            }
            require(!r.left);
        }
        require(!stream.left); Bytes restored; restored.reserve(source_len);
        for(size_t i=0;i<parts.size();i+=workers) {
            std::vector<std::future<Bytes>> jobs;
            for(size_t j=i;j<std::min(i+workers,parts.size());j++)
                jobs.push_back(std::async(std::launch::async,[&,j]{return decode_part(parts[j]);}));
            for(auto& job:jobs) { Bytes b=job.get(); restored.insert(restored.end(),b.begin(),b.end()); }
        }
        require(restored.size()==source_len);
        std::ofstream out(argv[2],std::ios::binary);
        out.write(reinterpret_cast<const char*>(restored.data()),restored.size()); require(bool(out));
        return 0;
    } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
