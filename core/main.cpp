#include "book.hpp"
#include <atomic>
#include <cmath>
#include <array>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <thread>
#include <numeric>
#include <random>
#include <memory>
using namespace cq;
using Clock=std::chrono::steady_clock;
using Ns=std::chrono::nanoseconds;
double elapsed(Clock::time_point x){return std::chrono::duration<double,std::nano>(Clock::now()-x).count();}
double percentile(std::vector<double> v,double p){if(v.empty())return 0;std::sort(v.begin(),v.end());return v[std::min(v.size()-1,(size_t)std::ceil(p*v.size())-1)];}
void print_levels(const Levels& l,bool reverse,size_t limit=10){
    std::cout<<"[";size_t n=0;
    auto out=[&](auto& a){if(n++)std::cout<<",";std::cout<<"["<<a.first<<","<<a.second.qty<<"]";};
    if(reverse){for(auto i=l.rbegin();i!=l.rend()&&n<limit;++i)out(*i);}else{for(auto i=l.begin();i!=l.end()&&n<limit;++i)out(*i);}
    std::cout<<"]";
}
void snapshot(const Book& b){
    std::cout<<"{\"seq\":"<<b.last_seq<<",\"ts_ns\":"<<b.last_ts<<",\"bid\":"<<(b.bids().empty()?0:b.bids().rbegin()->first)<<",\"ask\":"<<(b.asks().empty()?0:b.asks().begin()->first)<<",\"bids\":";print_levels(b.bids(),true);
    std::cout<<",\"asks\":";print_levels(b.asks(),false);std::cout<<"}";
}
std::vector<Event> read_csv(const std::string& path){
    std::ifstream f(path);if(!f)throw std::runtime_error("cannot open input");
    std::string line;std::getline(f,line);if(!line.empty()&&line.back()=='\r')line.pop_back();if(line!="ts_ns,seq,type,side,id,price,qty")throw std::runtime_error("invalid CSV header");
    std::vector<Event> v;
    while(std::getline(f,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        if(line.empty())continue;
        std::stringstream s(line);std::array<std::string,7>a{};
        for(auto& x:a)if(!std::getline(s,x,','))throw std::runtime_error("invalid event fields");
        if(s.peek()!=EOF||a[2].size()!=1||a[3].size()!=1)throw std::runtime_error("invalid event fields");
        auto integer=[&](int k){size_t pos=0;auto x=std::stoll(a[k],&pos);if(pos!=a[k].size())throw std::runtime_error("invalid integer");return x;};
        v.push_back({integer(0),integer(1),a[2][0],a[3][0],integer(4),integer(5),integer(6)});
        if(v.size()>1000000)throw std::runtime_error("event limit exceeded");
    }return v;
}
std::vector<Event> workload(size_t n,std::uint64_t seed=42){
    std::mt19937_64 r(seed);std::vector<Event> e;e.reserve(n);
    for(size_t i=1;i<=n;i++){
        char side=(r()%2)?'B':'S';i64 px=10000+(i64)(r()%31)-15;
        e.push_back({(i64)i*1000,(i64)i,'A',side,(i64)i,px,(i64)(r()%15+1)});
    }return e;
}
template<size_t N> class Ring{
    static_assert((N&(N-1))==0);
    std::array<Event,N> a{};
    alignas(64) std::atomic<size_t> head{0};
    alignas(64) std::atomic<size_t> tail{0};
public:
    bool push(const Event& e){auto h=head.load(std::memory_order_relaxed);if(h-tail.load(std::memory_order_acquire)==N)return false;a[h&(N-1)]=e;head.store(h+1,std::memory_order_release);return true;}
    bool pop(Event& e){auto t=tail.load(std::memory_order_relaxed);if(t==head.load(std::memory_order_acquire))return false;e=a[t&(N-1)];tail.store(t+1,std::memory_order_release);return true;}
};
void replay(const std::vector<Event>& events,size_t stride){
    Book b;std::vector<double> timings;timings.reserve(events.size());std::cout<<"{\"snapshots\":[";bool first=true;
    for(size_t i=0;i<events.size();i++){
        auto t=Clock::now();b.apply(events[i]);timings.push_back(elapsed(t));
        if(i%stride==0||i+1==events.size()){if(!first)std::cout<<",";first=false;snapshot(b);}
    }
    if(!b.valid())throw std::runtime_error("book invariant violated");
    double total=std::accumulate(timings.begin(),timings.end(),0.0);
    std::cout<<"],\"trades\":[";first=true;
    for(auto& t:b.trades){if(!first)std::cout<<",";first=false;std::cout<<"{\"ts_ns\":"<<t.ts<<",\"seq\":"<<t.seq<<",\"maker\":"<<t.maker<<",\"taker\":"<<t.taker<<",\"price\":"<<t.price<<",\"qty\":"<<t.qty<<",\"aggressor\":\""<<t.aggressor<<"\"}";}
    std::cout<<"],\"summary\":{\"events\":"<<b.processed<<",\"trades\":"<<b.trades.size()<<",\"volume\":"<<b.volume<<",\"rejected\":"<<b.rejected<<",\"gaps\":"<<b.gaps<<",\"active_orders\":"<<b.active()<<",\"digest\":\""<<b.digest()<<"\",\"events_per_second\":"<<(total?events.size()*1e9/total:0)<<",\"p50_ns\":"<<percentile(timings,.5)<<",\"p99_ns\":"<<percentile(timings,.99)<<",\"p999_ns\":"<<percentile(timings,.999)<<"},\"final\":";
    snapshot(b);std::cout<<"}\n";
}
void benchmark(size_t n){
    auto events=workload(n);Book serial;serial.trades.reserve(n);auto start=Clock::now();for(auto& e:events)serial.apply(e);double serial_ns=elapsed(start);
    Book piped;piped.trades.reserve(n);auto ring=std::make_unique<Ring<4096>>();start=Clock::now();
    std::thread producer([&]{for(auto& e:events)while(!ring->push(e))std::this_thread::yield();});
    for(size_t i=0;i<n;i++){Event e{};while(!ring->pop(e))std::this_thread::yield();piped.apply(e);}producer.join();double pipeline_ns=elapsed(start);
    if(!serial.valid()||!piped.valid()||serial.digest()!=piped.digest()||serial.trades.size()!=piped.trades.size()||serial.volume!=piped.volume)throw std::runtime_error("pipeline mismatch");
    std::cout<<"{\"events\":"<<n<<",\"serial_events_per_second\":"<<n*1e9/serial_ns<<",\"pipeline_events_per_second\":"<<n*1e9/pipeline_ns<<",\"serial_ns\":"<<serial_ns<<",\"pipeline_ns\":"<<pipeline_ns<<",\"identical\":true,\"digest\":\""<<serial.digest()<<"\"}\n";
}
void tests(){
    auto check=[](bool x){if(!x)throw std::runtime_error("self-test failed");};
    Book b;check(b.apply({0,1,'A','S',1,101,10}));check(b.apply({1,2,'A','S',2,101,8}));check(b.apply({2,3,'A','B',3,101,12}));
    check(b.trades.size()==2&&b.trades[0].maker==1&&b.trades[1].maker==2&&b.asks().begin()->second.qty==6);
    check(b.apply({3,4,'C','S',2,0,0}));check(b.asks().empty()&&b.valid());
    check(!b.apply({5,6,'C','S',99,0,0})&&b.gaps==1&&b.rejected==1);
    check(b.apply({6,7,'A','B',4,100,4}));check(!b.apply({7,8,'A','B',4,100,1}));check(b.valid());
    bool threw=false;try{b.apply({7,8,'A','B',5,100,1});}catch(const std::runtime_error&){threw=true;}check(threw);
    Book x;for(auto& e:workload(20000))x.apply(e);check(x.valid());std::cout<<"C++ self-tests passed\n";
}
int main(int argc,char**argv){
    try{
        std::cout<<std::setprecision(12);
        if(argc>=2&&std::string(argv[1])=="selftest"){tests();return 0;}
        if(argc>=3&&std::string(argv[1])=="replay"){size_t stride=argc>3?std::stoull(argv[3]):100;if(!stride)throw std::runtime_error("stride must be positive");replay(read_csv(argv[2]),stride);return 0;}
        if(argc>=2&&std::string(argv[1])=="bench"){size_t n=argc>2?std::stoull(argv[2]):100000;if(n<1||n>1000000)throw std::runtime_error("invalid count");benchmark(n);return 0;}
        std::cerr<<"Usage: chronosq replay FILE [stride] | bench [count] | selftest\n";return 2;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
