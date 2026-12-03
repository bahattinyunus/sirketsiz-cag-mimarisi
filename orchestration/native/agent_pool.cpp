#include "agent_pool.hpp"

#include <sstream>

namespace sovereign {

std::string AgentThreadPool::format_metrics(const PoolMetrics& m) {
    std::ostringstream os;
    os << "threads=" << m.thread_count
       << " completed=" << m.completed_tasks
       << " failed=" << m.failed_tasks
       << " pending=" << m.pending_tasks
       << " heartbeat_ms=" << m.last_heartbeat_epoch_ms;
    return os.str();
}

}  // namespace sovereign
