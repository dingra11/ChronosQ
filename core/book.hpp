#pragma once
#include <algorithm>
#include <cstdint>
#include <deque>
#include <list>
#include <map>
#include <stdexcept>
#include <unordered_map>
#include <vector>
#include <string>
#include <limits>
namespace cq {
using i64 = std::int64_t;
struct Event { i64 ts, seq; char type, side; i64 id, price, qty; };
struct Order { i64 id, qty; };
struct Trade { i64 ts, seq, maker, taker, price, qty; char aggressor; };
struct Level { std::list<Order> fifo; i64 qty=0; };
using Levels=std::map<i64,Level>;
struct Locator { char side; i64 price; std::list<Order>::iterator it; };
class Book {
    Levels bids_, asks_; std::unordered_map<i64,Locator> locations_;
    Levels& levels(char s){return s=='B'?bids_:asks_;}
    void erase(i64 id) {
        auto loc=locations_.at(id); auto& side=levels(loc.side); auto p=side.find(loc.price);
        p->second.qty-=loc.it->qty; p->second.fifo.erase(loc.it); locations_.erase(id);
        if(p->second.fifo.empty()) side.erase(p);
    }
public:
    i64 gaps=0, rejected=0, processed=0, volume=0, last_seq=0,last_ts=-1;
    std::vector<Trade> trades;
    explicit Book(bool reserve=true){if(reserve) locations_.reserve(32768);}
    Book(const Book&)=delete; Book& operator=(const Book&)=delete;
    const Levels& bids()const{return bids_;} const Levels& asks()const{return asks_;}
    i64 active()const{return locations_.size();}
    bool apply(const Event& e) {
        if(e.seq<=last_seq || e.ts<last_ts || e.ts<0) throw std::runtime_error("non-monotone sequence or time");
        if(last_seq&&e.seq>last_seq+1) gaps+=e.seq-last_seq-1;
        last_seq=e.seq;last_ts=e.ts;processed++;
        if(e.type=='C') {
            if(!locations_.contains(e.id)){rejected++;return false;}
            erase(e.id);return true;
        }
        if(e.type!='A'||(e.side!='B'&&e.side!='S')||e.id<=0||e.price<=0||e.price>1000000000||e.qty<=0||e.qty>1000000000||locations_.contains(e.id)){
            rejected++;return false;
        }
        i64 remaining=e.qty; auto& contra=levels(e.side=='B'?'S':'B');
        while(remaining&&!contra.empty()){
            auto p=e.side=='B'?contra.begin():std::prev(contra.end());
            if(e.side=='B'?p->first>e.price:p->first<e.price) break;
            auto& level=p->second;auto& maker=level.fifo.front();
            i64 q=std::min(remaining,maker.qty);i64 maker_id=maker.id;
            trades.push_back({e.ts,e.seq,maker_id,e.id,p->first,q,e.side});
            remaining-=q;maker.qty-=q;level.qty-=q;volume+=q;
            if(!maker.qty)erase(maker_id);
        }
        if(remaining){
            auto& l=levels(e.side)[e.price];l.fifo.push_back({e.id,remaining});l.qty+=remaining;
            locations_.emplace(e.id,Locator{e.side,e.price,std::prev(l.fifo.end())});
        }
        return true;
    }
    bool valid()const{
        size_t n=0;
        if(!bids_.empty()&&!asks_.empty()&&bids_.rbegin()->first>=asks_.begin()->first)return false;
        for(char s: {'B','S'})for(auto& [p,l]:(s=='B'?bids_:asks_)){
            i64 q=0;for(auto it=l.fifo.begin();it!=l.fifo.end();++it){
                n++;q+=it->qty;auto f=locations_.find(it->id);
                if(it->qty<=0||f==locations_.end()||f->second.side!=s||f->second.price!=p||f->second.it!=it)return false;
            }
            if(q!=l.qty||l.fifo.empty())return false;
        }
        return n==locations_.size();
    }
    std::uint64_t digest()const {
        std::uint64_t h=14695981039346656037ULL;
        auto add=[&](std::uint64_t x){for(int i=0;i<8;i++){h^=(x>>(8*i))&255;h*=1099511628211ULL;}};
        for(char s: {'B','S'})for(auto& [p,l]:(s=='B'?bids_:asks_))for(auto& o:l.fifo){add(s);add(p);add(o.id);add(o.qty);}
        return h;
    }
};
}
