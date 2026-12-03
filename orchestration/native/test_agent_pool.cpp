#include "agent_pool.hpp"

#include <atomic>
#include <cassert>
#include <chrono>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include <thread>
#include <vector>

int main() {
    using namespace sovereign;

    // 1. Verify priority dispatch order with single worker blocked initially
    {
        AgentThreadPool pool(1);
        std::mutex gate_mtx;
        std::unique_lock gate(gate_mtx);

        std::vector<int> execution_order;
        std::mutex order_mtx;

        auto blocker = pool.submit(Priority::Critical, "bootstrap", [&gate_mtx]() {
            std::lock_guard lk(gate_mtx);
        });

        auto low_fut = pool.submit(Priority::Low, "logs", [&]() {
            std::lock_guard lk(order_mtx);
            execution_order.push_back(3);
        });
        auto normal_fut = pool.submit(Priority::Normal, "general", [&]() {
            std::lock_guard lk(order_mtx);
            execution_order.push_back(2);
        });
        auto crit_fut = pool.submit(Priority::Critical, "ebpf", [&]() {
            std::lock_guard lk(order_mtx);
            execution_order.push_back(1);
        });

        gate.unlock();
        blocker.get();
        crit_fut.get();
        normal_fut.get();
        low_fut.get();

        assert(execution_order.size() == 3);
        assert((execution_order == std::vector<int>{1, 2, 3}));
    }

    // 2. Verify concurrent workload and metrics
    {
        AgentThreadPool pool(4);
        std::atomic<int> counter{0};
        std::vector<std::future<int>> futures;
        for (int i = 0; i < 64; ++i) {
            futures.push_back(pool.submit(Priority::Normal, "edge", [&counter, i]() {
                counter.fetch_add(1, std::memory_order_relaxed);
                return i * 2;
            }));
        }

        int sum = 0;
        for (auto& f : futures) {
            sum += f.get();
        }
        assert(counter.load() == 64);
        assert(sum == 63 * 64);

        const auto m = pool.metrics();
        assert(m.completed_tasks == 64);
        assert(m.failed_tasks == 0);
        std::cout << "C++20 AgentThreadPool verified: "
                  << AgentThreadPool::format_metrics(m) << "\n";
    }

    // 3. Verify exception isolation in worker task
    {
        AgentThreadPool pool(2);
        auto bad = pool.submit(Priority::High, "cuda", []() -> int {
            throw std::runtime_error("simulated CUDA illegal memory access");
        });
        bool caught = false;
        try {
            bad.get();
        } catch (const std::runtime_error&) {
            caught = true;
        }
        assert(caught);

        auto ok = pool.submit(Priority::High, "cuda", []() -> int { return 42; });
        assert(ok.get() == 42);
    }

    return 0;
}
