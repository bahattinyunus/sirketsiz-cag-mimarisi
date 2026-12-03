#pragma once

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <future>
#include <mutex>
#include <queue>
#include <string>
#include <thread>
#include <vector>

namespace sovereign {

enum class Priority : std::uint8_t {
    Critical = 0,
    High = 1,
    Normal = 2,
    Low = 3,
    Background = 4
};

struct AgentTask {
    Priority priority{Priority::Normal};
    std::uint64_t sequence{0};
    std::string domain{"general"};
    std::function<void()> fn;

    // std::priority_queue puts the largest element on top; invert comparison
    bool operator<(const AgentTask& other) const noexcept {
        if (priority != other.priority) {
            return static_cast<std::uint8_t>(priority) >
                   static_cast<std::uint8_t>(other.priority);
        }
        return sequence > other.sequence;
    }
};

struct PoolMetrics {
    std::size_t thread_count{0};
    std::uint64_t completed_tasks{0};
    std::uint64_t failed_tasks{0};
    std::size_t pending_tasks{0};
    std::int64_t last_heartbeat_epoch_ms{0};
};

class AgentThreadPool {
public:
    explicit AgentThreadPool(
        std::size_t num_threads = std::thread::hardware_concurrency()) {
        if (num_threads == 0) {
            num_threads = 2;
        }
        touch_heartbeat();
        workers_.reserve(num_threads);
        for (std::size_t i = 0; i < num_threads; ++i) {
            workers_.emplace_back([this](std::stop_token st) { worker_loop(st); });
        }
    }

    ~AgentThreadPool() {
        shutdown();
    }

    AgentThreadPool(const AgentThreadPool&) = delete;
    AgentThreadPool& operator=(const AgentThreadPool&) = delete;

    template <typename F>
    auto submit(Priority priority, std::string domain, F&& func)
        -> std::future<std::invoke_result_t<F>> {
        using ReturnT = std::invoke_result_t<F>;
        auto task_ptr = std::make_shared<std::packaged_task<ReturnT()>>(
            std::forward<F>(func));
        std::future<ReturnT> fut = task_ptr->get_future();

        {
            std::lock_guard lock(mutex_);
            if (stopping_) {
                throw std::runtime_error("AgentThreadPool is shutting down");
            }
            const std::uint64_t seq = sequence_counter_++;
            queue_.push(AgentTask{
                priority,
                seq,
                std::move(domain),
                [task_ptr]() { (*task_ptr)(); },
            });
        }
        cv_.notify_one();
        return fut;
    }

    void shutdown() noexcept {
        {
            std::lock_guard lock(mutex_);
            if (stopping_) {
                return;
            }
            stopping_ = true;
        }
        for (auto& worker : workers_) {
            worker.request_stop();
        }
        cv_.notify_all();
        workers_.clear();
    }

    PoolMetrics metrics() const {
        std::lock_guard lock(mutex_);
        return PoolMetrics{
            workers_.size(),
            completed_.load(std::memory_order_relaxed),
            failed_.load(std::memory_order_relaxed),
            queue_.size(),
            last_heartbeat_ms_.load(std::memory_order_relaxed),
        };
    }

    static std::string format_metrics(const PoolMetrics& m);

private:
    void touch_heartbeat() noexcept {
        const auto now_ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                                std::chrono::steady_clock::now().time_since_epoch())
                                .count();
        last_heartbeat_ms_.store(now_ms, std::memory_order_relaxed);
    }

    void worker_loop(std::stop_token stop_token) {
        while (true) {
            AgentTask task;
            {
                std::unique_lock lock(mutex_);
                cv_.wait(lock, stop_token, [this]() {
                    return stopping_ || !queue_.empty();
                });

                if ((stopping_ || stop_token.stop_requested()) && queue_.empty()) {
                    return;
                }
                if (queue_.empty()) {
                    continue;
                }
                task = std::move(const_cast<AgentTask&>(queue_.top()));
                queue_.pop();
            }

            touch_heartbeat();
            try {
                if (task.fn) {
                    task.fn();
                }
                completed_.fetch_add(1, std::memory_order_relaxed);
            } catch (...) {
                failed_.fetch_add(1, std::memory_order_relaxed);
            }
            touch_heartbeat();
        }
    }

    mutable std::mutex mutex_;
    std::condition_variable_any cv_;
    std::priority_queue<AgentTask> queue_;
    std::vector<std::jthread> workers_;
    std::uint64_t sequence_counter_{0};
    bool stopping_{false};
    std::atomic<std::uint64_t> completed_{0};
    std::atomic<std::uint64_t> failed_{0};
    std::atomic<std::int64_t> last_heartbeat_ms_{0};
};

}  // namespace sovereign
