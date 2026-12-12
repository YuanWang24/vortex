// Copyright © 2019-2023
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
// http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

#include "rtu_memory.h"

#include <algorithm>
#include <cassert>
#include <charconv>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <string>

#include "rtu_types.h"   // Context, CtxState, PerfStats

namespace vortex { namespace rtu {

namespace {
// Demand contexts and speculative reads share one table.
constexpr uint32_t kMshrEntries = VX_CFG_RTU_NUM_CTX;

uint32_t read_limit(const char* name, uint32_t fallback) {
  const char* value = std::getenv(name);
  if (value == nullptr || *value == '\0') return fallback;
  const char* end = value + std::strlen(value);
  uint32_t limit = 0;
  auto parsed = std::from_chars(value, end, limit);
  if (parsed.ec != std::errc{} || parsed.ptr != end || limit == 0)
    throw std::invalid_argument(std::string(name) + " requires a positive integer");
  return limit;
}
}  // namespace

MemoryEngine::MemoryEngine(std::vector<Context>& contexts,
                           std::vector<SimChannel<MemReq>>& dcache_req,
                           std::vector<SimChannel<MemRsp>>& dcache_rsp,
                           PerfStats& perf)
    : contexts_(contexts), dcache_req_(dcache_req), dcache_rsp_(dcache_rsp),
      perf_(perf), buffer_entries_(read_limit("VX_RTU_PF_BUFFER", 0)),
      also_save_demands_(std::getenv("VX_RTU_DEMAND_BUFFER") != nullptr), prefetch_budget_(read_limit("VX_RTU_TTP_BUDGET", 1)),
      occupancy_limit_(read_limit("VX_RTU_TTP_OCC_LIMIT", 0)),
      track_reuse_(std::getenv("VX_RTU_STATS") != nullptr) {}

void MemoryEngine::reset() {
  mshr_.assign(kMshrEntries, Mshr{});
  pending_.clear();

  prefetch_queue_.clear();
  saved_.clear();
  prefetch_pending_ = 0;
  completed_without_demand_.clear();

  next_tag_ = 0;
  rr_ctx_   = 0;
}

void MemoryEngine::enqueue_prefetch(uint64_t addr) {
  constexpr size_t kQueueDepth = 16;
  if (prefetch_queue_.size() == kQueueDepth) return;
  if (std::find(prefetch_queue_.begin(), prefetch_queue_.end(), addr)
      != prefetch_queue_.end()) return;
  for (const auto& entry : mshr_) {
    if (entry.valid && entry.addr == addr) return;
  }
  for (const auto& line : saved_) if (line.addr == addr) return;
  prefetch_queue_.push_back(addr);
}

void MemoryEngine::issue_memory() {
  if (mshr_.empty()) mshr_.assign(kMshrEntries, Mshr{});
  const uint32_t nctx = uint32_t(contexts_.size());
  bool issued_this_tick = false;

  for (auto& port : dcache_req_) {
    if (port.full()) continue;

    // SELECT — round-robin so a context that keeps losing eventually wins.
    uint32_t leader = nctx;
    for (uint32_t i = 0; i < nctx; ++i) {
      uint32_t idx = (rr_ctx_ + i) % nctx;
      if (contexts_[idx].state == CtxState::REQ) { leader = idx; break; }
    }
    const bool prefetch = leader == nctx;
    if (prefetch && (prefetch_pending_ >= prefetch_budget_ || prefetch_queue_.empty())) break;
    if (prefetch && occupancy_limit_ != 0 && pending_.size() >= occupancy_limit_) {
      ++pressure_deferrals_;
      break;
    }
    const uint64_t addr = prefetch ? prefetch_queue_.front()
                                   : contexts_[leader].req_addr;
    if (!prefetch) rr_ctx_ = (leader + 1) % nctx;

    if (buffer_entries_ && !prefetch) {
      // Only speculative responses enter this bounded FIFO; ordinary demand
      // reads still go through the original cache and tracking path.
      auto saved = std::find_if(saved_.begin(), saved_.end(),
                                [addr](const SavedLine& item) { return item.addr == addr; });
      if (saved != saved_.end()) {
        Context& cx = contexts_[leader];
        cx.lines[addr] = saved->data;
        cx.state = CtxState::PROBE;
        ++pf_buffer_hits_;
        if (track_reuse_ && completed_without_demand_.erase(addr)) ++demand_after_response_;
        continue;
      }
      auto flight = std::find_if(mshr_.begin(), mshr_.end(), [addr](const Mshr& item) {
        return item.valid && item.speculative && item.addr == addr && item.waiters.empty();
      });
      if (flight != mshr_.end()) {
        flight->waiters.push_back(leader);
        flight->observed_demand = true;
        contexts_[leader].state = CtxState::WAIT;
        ++pf_flight_joins_;
        if (track_reuse_) ++demand_before_response_;
        continue;
      }
    }

    // Allocate an entry and issue exactly one load for the whole group.
    uint32_t eidx = kMshrEntries;
    for (uint32_t i = 0; i < mshr_.size(); ++i) {
      if (!mshr_[i].valid) { eidx = i; break; }
    }
    if (eidx == kMshrEntries) {
      // Table full: the group stays in REQ and retries. Back-pressure, not a
      // correctness issue — but it caps memory-level parallelism, which is the
      // whole cost of a shallow table.
      if (!prefetch) ++perf_.mshr_full_stalls;
      break;
    }

    Mshr& e = mshr_[eidx];
    e.valid = true;
    e.observed_demand = false;
    e.speculative = prefetch;
    e.addr  = addr;
    assert(e.waiters.empty());
    if (!prefetch) e.waiters.push_back(leader);
    if (track_reuse_) {
      // Credit each prefetch at most once, until a newer prefetch of the same line.
      bool completed = completed_without_demand_.erase(addr) != 0;
      if (!prefetch) {
        if (completed) ++demand_after_response_;
        for (auto& other : mshr_) {
          if (other.valid && other.waiters.empty() && other.addr == addr && !other.observed_demand) {
            other.observed_demand = true;
            ++demand_before_response_;
          }
        }
      }
    }

    uint32_t tag = next_tag_++;
    pending_[tag] = eidx;
    peak_outstanding_ = std::max<uint64_t>(peak_outstanding_, pending_.size());

    MemReq m;
    m.addr    = addr;
    m.op      = MemOp::LD;
    m.tag     = tag;
    m.hart_id = 0;
    m.uuid    = 0;
    port.send(m);

    auto queued = std::find(prefetch_queue_.begin(), prefetch_queue_.end(), addr);
    if (queued != prefetch_queue_.end()) prefetch_queue_.erase(queued);
    if (prefetch) {
      ++prefetch_pending_;
      ++prefetches_issued_;
    } else {
      contexts_[leader].state = CtxState::WAIT;
      ++perf_.mem_reads;
    }
    issued_this_tick = true;
  }

  if (issued_this_tick) ++perf_.mem_issue_ticks;
}

void MemoryEngine::drain_mem_rsp() {
  // One response per port per cycle: the fill path is a single-line-wide drain,
  // and an unbounded drain would hide the memory pipeline's cost entirely.
  for (auto& ch : dcache_rsp_) {
    if (ch.empty()) continue;
    auto& rsp = ch.peek();
    auto it = pending_.find(uint32_t(rsp.tag));
    if (it == pending_.end()) {
      ch.pop();
      continue;
    }
    Mshr& e = mshr_.at(it->second);
    pending_.erase(it);

    if (buffer_entries_ && rsp.data && (e.speculative || also_save_demands_)) {
      const auto prior = std::find_if(saved_.begin(), saved_.end(),
                                      [&](const SavedLine& line) { return line.addr == e.addr; });
      if (prior == saved_.end()) {
        if (saved_.size() == buffer_entries_) saved_.pop_front();
        saved_.push_back({e.addr, {}});
        std::memcpy(saved_.back().data.data(), rsp.data->data(), VX_CFG_MEM_BLOCK_SIZE);
      }
    }
    if (e.speculative) {
      assert(prefetch_pending_ != 0);
      --prefetch_pending_;
      ++prefetches_completed_;
      if (track_reuse_ && !e.observed_demand)
        completed_without_demand_.insert(e.addr);
    }
    
    for (uint32_t c : e.waiters) {
      Context& cx = contexts_.at(c);
      // A retired context waiting on a line means the group was formed from
      // something other than a live request, which selecting only a context in
      // REQ is meant to make impossible.
      assert(cx.state != CtxState::DONE && "RTU: retired context in a fill group");
      if (!cx.valid || cx.state != CtxState::WAIT) continue;
      if (rsp.data) {
        std::memcpy(cx.lines[e.addr].data(), rsp.data->data(),
                    VX_CFG_MEM_BLOCK_SIZE);
      }
      cx.state = CtxState::PROBE;
    }
    e.valid = false;
    e.waiters.clear();
    ch.pop();
  }
}

}}  // namespace vortex::rtu
