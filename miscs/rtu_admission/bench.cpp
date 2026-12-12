#include "rtu_core.h"
#include "cache.h"
#include <raytrace.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <deque>
#include <iostream>
#include <numeric>
#include <random>
#include <stdexcept>

using namespace vortex;
using namespace vortex::raytrace;

namespace {
constexpr uint32_t kRays = 256;
constexpr uint64_t kSceneAddress = 0x10000000;
constexpr uint64_t kResponseLatency = 80;

std::vector<host_tri_t> triangles(bool layered) {
  std::vector<host_tri_t> result;
  for (int z = 0; z < (layered ? 6 : 1); ++z) {
    for (int y = 0; y < 4; ++y) {
      for (int x = 0; x < 4; ++x) {
        host_tri_t tri{};
        const float extent = layered ? 1.45f : 0.94f;
        const float left = x + (z % 2 ? -0.23f : -0.06f);
        const float top = y + (z % 3 ? -0.19f : -0.07f);
        tri.v0[0] = left;          tri.v0[1] = top;
        tri.v1[0] = left + extent; tri.v1[1] = top;
        tri.v2[0] = left;          tri.v2[1] = top + extent;
        if (z % 2) {
          tri.v0[0] += extent;
          tri.v0[1] += extent;
        }
        tri.v0[2] = tri.v1[2] = tri.v2[2] = 2.f + z + (4 * y + x) * 0.009f;
        tri.flags = RTU_BVH_FLAG_OPAQUE;
        result.push_back(tri);
      }
    }
  }
  return result;
}

struct Ray {
  float x, y, dx, dy;
  float hit_t = 100.f;
  int prim = -1;
};

Ray reference_ray(uint32_t pixel, const std::vector<host_tri_t>& tris, bool mix_directions) {
  float x = (pixel % 16 + 0.371f) / 4.f;
  float y = (pixel / 16 + 0.529f) / 4.f;
  Ray ray{x, y, 0.011f * (x - 2.f), 0.013f * (y - 2.f)};
  if (mix_directions) {
    // Each pixel has a repeatable pair of independent-looking slopes. Adjacent
    // lanes can point into different octants even with contiguous origins.
    std::mt19937 generator(254u + pixel);
    auto slope = [&]() {
      const float unit = float(generator() >> 8) / 16777216.f;
      return (2.f * unit - 1.f) * 0.7f;
    };
    ray.dx = slope();
    ray.dy = slope();
  }
  for (size_t i = 0; i < tris.size(); ++i) {
    const auto& t = tris[i];
    float z = t.v0[2];
    if (z >= ray.hit_t) continue;
    float px = x + z * ray.dx - t.v0[0];
    float py = y + z * ray.dy - t.v0[1];
    float ax = t.v1[0] - t.v0[0], ay = t.v1[1] - t.v0[1];
    float bx = t.v2[0] - t.v0[0], by = t.v2[1] - t.v0[1];
    float det = ax * by - ay * bx;
    float u = (px * by - py * bx) / det, v = (ax * py - ay * px) / det;
    if (u >= 0.f && v >= 0.f && u + v <= 1.f) {
      ray.prim = int(i);
      ray.hit_t = z;
    }
  }
  return ray;
}

Cache::Config cache_config(uint32_t bytes) {
  const uint8_t line_bits = log2ceil(VX_CFG_MEM_BLOCK_SIZE);
  Cache::Config cfg{false, bytes, line_bits, line_bits, 2, VX_CFG_RTCACHE_NUM_WAYS,
                    log2ceil(VX_CFG_RTCACHE_NUM_BANKS), VX_CFG_XLEN, 1, 1,
                    false, false, VX_CFG_RTCACHE_MSHR_SIZE, 2, VX_CFG_L2_REPL_POLICY, false};
  cfg.mem_rsp_queue = VX_CFG_RTCACHE_MRSQ_SIZE != 0;
  cfg.mem_rsp_slice = true;
  return cfg;
}

struct Return {
  uint64_t ready;
  MemRsp response;
};

struct Observation {
  uint64_t line = 0;
  uint64_t request = 0;
  uint64_t response = 0;
  std::shared_ptr<mem_block_t> payload;
  bool speculative = false;
};

void report_timeliness(const std::vector<Observation>& reads) {
  std::unordered_map<uint64_t, const Observation*> latest;
  unsigned prefetches = 0, late = 0, timely_reused = 0, refetched = 0;
  for (const auto& read : reads) {
    if (read.speculative) {
      ++prefetches;
      latest[read.line] = &read;
    } else if (auto seen = latest.find(read.line); seen != latest.end()) {
      const auto& pf = *seen->second;
      if (!pf.response || read.request <= pf.response)
        ++late;
      else if (read.payload && read.payload == pf.payload)
        ++timely_reused;
      else
        ++refetched;
      latest.erase(seen);
    }
  }
  std::cout << " obs_prefetches=" << prefetches << " timely_reused=" << timely_reused
            << " late=" << late << " different_fill=" << refetched
            << " no_demand_before_next_prefetch_or_end=" << prefetches - late - timely_reused - refetched;
}
}

int main(int argc, char** argv) {
  if (argc != 5) throw std::runtime_error("usage: bench tiles|layers raster|shuffled|mixed-directions CACHE_BYTES LINE_INTERVAL");
  const std::string scene_name = argv[1], order = argv[2];
  if ((scene_name != "tiles" && scene_name != "layers")
      || (order != "raster" && order != "shuffled" && order != "mixed-directions"))
    throw std::runtime_error("invalid workload");
  const uint32_t bytes = std::stoul(argv[3]), interval = std::stoul(argv[4]);
  if (bytes < VX_CFG_RTCACHE_NUM_WAYS * VX_CFG_MEM_BLOCK_SIZE || (bytes & (bytes - 1)) || !interval)
    throw std::runtime_error("invalid memory configuration");
  const auto tris = triangles(scene_name == "layers");
  std::vector<uint8_t> scene;
  uint64_t root;
  if (!build_bvh_scene<4>({tris.data(), uint32_t(tris.size()), 0}, scene, root))
    throw std::runtime_error("BVH construction failed");
  scene.resize((scene.size() + VX_CFG_MEM_BLOCK_SIZE - 1) / VX_CFG_MEM_BLOCK_SIZE * VX_CFG_MEM_BLOCK_SIZE);
  std::vector<uint32_t> pixels(kRays);
  std::iota(pixels.begin(), pixels.end(), 0);
  if (order == "shuffled") {
    uint32_t seed = 254;
    for (uint32_t n = kRays; n > 1; --n) {
      seed = 1664525u * seed + 1013904223u;
      std::swap(pixels[n-1], pixels[uint64_t(seed) * n >> 32]);
    }
  }
  std::vector<Ray> rays;
  for (auto px : pixels) rays.push_back(reference_ray(px, tris, order == "mixed-directions"));
  auto& platform = SimPlatform::instance();
  platform.initialize();
  auto rtu = RtuCore::Create("rtu", nullptr);
  auto cache = Cache::Create("rtcache", cache_config(bytes));
  rtu->dcache_req_out[0].bind(&cache->core_req_in[0]);
  cache->core_rsp_out[0].bind(&rtu->dcache_rsp_in[0]);
  std::vector<Observation> reads;
  auto record = [&](size_t tag) -> Observation& {
    if (tag >= reads.size()) reads.resize(tag + 1);
    return reads[tag];
  };
  cache->core_req_in[0].tx_callback([&](const MemReq& req, uint64_t cycle) {
    auto& entry = record(req.tag);
    entry.request = cycle;
    entry.line = req.addr;
  });
  rtu->dcache_rsp_in[0].tx_callback([&](const MemRsp& rsp, uint64_t cycle) {
    auto& entry = record(rsp.tag);
    entry.response = cycle;
    entry.payload = rsp.data;
  });
  platform.reset();
  uint32_t submitted = 0, checked = 0;
  std::array<bool, kRays> seen{};
  uint64_t next_line = 0, line_reads = 0;
  std::deque<Return> pending;
  while (checked < kRays) {
    const uint64_t now = platform.cycles();
    if (now > 5000000) throw std::runtime_error("RTU timeout");
    if (submitted < kRays && !rtu->rtu_req_in[0].full()) {
      int slot = rtu->allocate_slot(0);
      if (slot >= 0) {
        RtuReq req;
        req.slot_idx = uint32_t(slot);
        req.tag = submitted;
        for (unsigned t = 0; t < VX_CFG_NUM_THREADS; ++t) {
          const auto& ray = rays.at(submitted + t);
          req.tmask_bits |= 1ull << t;
          req.scene_root[t] = kSceneAddress;
          req.origin_x[t] = ray.x; req.origin_y[t] = ray.y;
          req.dir_x[t] = ray.dx; req.dir_y[t] = ray.dy; req.dir_z[t] = 1.f;
          req.tmin[t] = 0.001f; req.tmax[t] = 100.f; req.cull_mask[t] = 0xff;
        }
        rtu->rtu_req_in[0].send(req);
        submitted += VX_CFG_NUM_THREADS;
      }
    }
    auto& miss = cache->mem_req_out[0];
    if (now >= next_line && !miss.empty()) {
      auto req = miss.peek();
      if (req.op != MemOp::LD || req.addr < kSceneAddress || req.addr - kSceneAddress + VX_CFG_MEM_BLOCK_SIZE > scene.size())
        throw std::runtime_error("invalid backing-memory request");
      auto data = std::make_shared<mem_block_t>();
      std::memcpy(data->data(), &scene.at(req.addr - kSceneAddress), data->size());
      pending.push_back({now + kResponseLatency, MemRsp(req.tag, req.hart_id, req.uuid, data)});
      miss.pop();
      ++line_reads;
      next_line = now + interval;
    }
    auto& fill = cache->mem_rsp_in[0];
    if (!pending.empty() && now >= pending.front().ready && !fill.full()) {
      fill.send(pending.front().response);
      pending.pop_front();
    }
    auto& done = rtu->rtu_rsp_out[0];
    if (!done.empty()) {
      auto rsp = done.peek();
      if (rsp.kind != RtuRspKind::TERMINAL) throw std::runtime_error("unexpected callback");
      for (unsigned t = 0; t < VX_CFG_NUM_THREADS; ++t) {
        const auto pixel = pixels.at(rsp.tag + t);
        if (seen.at(pixel)) throw std::runtime_error("duplicate terminal response");
        seen[pixel] = true;
        const auto& expected = rays.at(rsp.tag + t);
        bool hit = expected.prim >= 0;
        if (rsp.status[t] != (hit ? VX_RT_STS_DONE_HIT : VX_RT_STS_DONE_MISS)
            || !std::isfinite(rsp.hit_t[t]) || std::abs(rsp.hit_t[t] - expected.hit_t) > 1.e-4f
            || (hit && rsp.hit_primitive_id[t] != uint32_t(expected.prim)))
          throw std::runtime_error("intersection mismatch for pixel " + std::to_string(pixels.at(rsp.tag + t))
              + ", expected prim/t " + std::to_string(expected.prim) + "/" + std::to_string(expected.hit_t)
              + ", received status/prim/t " + std::to_string(rsp.status[t]) + "/"
              + std::to_string(rsp.hit_primitive_id[t]) + "/" + std::to_string(rsp.hit_t[t]));
        ++checked;
      }
      rtu->free_slot(rsp.slot_idx);
      done.pop();
    }
    if (checked < kRays) {
      const auto& stats = rtu->perf_stats();
      uint64_t issued = stats.mem_issue_ticks, demanded = stats.mem_reads;
      platform.tick();
      // One RT port issues sequential tags. A tick that issues without a demand
      // is a prefetch, so the observer does not add fields to simulated packets.
      if (stats.mem_issue_ticks != issued)
        record(issued).speculative = stats.mem_reads == demanded;
    }
  }
  const auto& p = rtu->perf_stats();
  const auto c = cache->perf_stats();
  std::cout << "cycles=" << platform.cycles() << " checked=" << checked
            << " hits=" << p.rays_hit << " misses=" << p.rays_miss
            << " wait_ticks=" << p.ctx_bound_ticks - p.ctx_active_ticks
            << " cache_reads=" << c.reads << " cache_read_misses=" << c.read_misses
            << " line_fills_requested=" << line_reads << " replacements=" << c.fill_replacements
            << " cache_mshr_stalls=" << c.mshr_stalls;
  report_timeliness(reads);
  std::cout << '\n';
  platform.finalize();
}
