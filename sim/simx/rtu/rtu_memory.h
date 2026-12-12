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
//
// PRISM RTU — the traversal front end's memory stage.
//
// Contexts discover the node they need one step at a time and park in REQ. This
// engine turns that into cache traffic:
//
//   SELECT — pick one context (round-robin, so no context starves).
//   MSHR   — allocate an entry for the line and issue exactly one load.
//
// Duplicate fetches are not coalesced: one context, one tag, one fetch. A
// coherent warp descending a shared tree therefore re-requests each node once
// per ray, and the caches absorb it.
//
// The response side fans one line out to every context waiting on its entry.

#ifndef _VX_RTU_MEMORY_H_
#define _VX_RTU_MEMORY_H_

#include <array>
#include <cstdint>
#include <deque>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "types.h"            // MemReq, MemRsp, SimChannel

namespace vortex { namespace rtu {

struct Context;
struct PerfStats;

class MemoryEngine {
public:
  MemoryEngine(std::vector<Context>& contexts,
               std::vector<SimChannel<MemReq>>& dcache_req,
               std::vector<SimChannel<MemRsp>>& dcache_rsp,
               PerfStats& perf);

  void reset();
  
  void enqueue_prefetch(uint64_t addr);
  uint64_t pf_buffer_hits() const { return pf_buffer_hits_; }
  uint64_t pf_flight_joins() const { return pf_flight_joins_; }
  uint64_t prefetches_issued() const { return prefetches_issued_; }
  uint64_t prefetches_completed() const { return prefetches_completed_; }
  uint64_t pressure_deferrals() const { return pressure_deferrals_; }
  uint64_t peak_outstanding() const { return peak_outstanding_; }
  uint32_t prefetch_budget() const { return prefetch_budget_; }
  uint32_t occupancy_limit() const { return occupancy_limit_; }
  uint64_t demand_before_response() const { return demand_before_response_; }
  uint64_t demand_after_response() const { return demand_after_response_; }
  uint64_t outstanding_entry_ticks() const { return outstanding_entry_ticks_; }
  uint64_t queued_candidate_ticks() const { return queued_candidate_ticks_; }
  void sample_busy_tick() {
    outstanding_entry_ticks_ += pending_.size();
    queued_candidate_ticks_ += prefetch_queue_.size();
  }

  // SELECT -> MSHR -> issue. At most one distinct line leaves the RTU
  // per port per tick.
  void issue_memory();

  // Drain one response per port; fan the line out to every waiting context.
  void drain_mem_rsp();

private:
  // One in-flight line fetch and the contexts riding on it — without
  // coalescing, always the single context that requested it.
  struct Mshr {
    bool     valid = false;
    bool     observed_demand = false;
    bool     speculative = false;
    uint64_t addr  = 0;
    std::vector<uint32_t> waiters;
  };

  std::vector<Context>& contexts_;
  std::vector<SimChannel<MemReq>>& dcache_req_;
  std::vector<SimChannel<MemRsp>>& dcache_rsp_;
  PerfStats& perf_;

  std::vector<Mshr>  mshr_;
  // Tag -> MSHR index. The tag is what comes back on the response; with merging
  // disabled each fetch still gets an entry, it just never gains a second
  // waiter, so one code path serves both.
  std::unordered_map<uint32_t, uint32_t> pending_;
  std::deque<uint64_t> prefetch_queue_;
  uint32_t next_tag_ = 0;
  uint32_t rr_ctx_   = 0;   // SELECT rotation

  // Read-only BVH lines returned by prefetches, invalidated at kernel reset.
  struct SavedLine {
    uint64_t addr;
    std::array<uint8_t, VX_CFG_MEM_BLOCK_SIZE> data;
  };
  std::deque<SavedLine> saved_;
  const uint32_t buffer_entries_;
  const bool also_save_demands_;
  uint64_t pf_buffer_hits_ = 0, pf_flight_joins_ = 0;
  const uint32_t prefetch_budget_;
  const uint32_t occupancy_limit_;
  uint32_t prefetch_pending_ = 0;
  uint64_t pressure_deferrals_ = 0;
  uint64_t peak_outstanding_ = 0;
  uint64_t prefetches_issued_ = 0;
  uint64_t prefetches_completed_ = 0;
  const bool track_reuse_;
  std::unordered_set<uint64_t> completed_without_demand_;
  uint64_t demand_before_response_ = 0;
  uint64_t demand_after_response_ = 0;
  uint64_t outstanding_entry_ticks_ = 0;
  uint64_t queued_candidate_ticks_ = 0;
};

}}  // namespace vortex::rtu

#endif  // _VX_RTU_MEMORY_H_
