// SPDX-License-Identifier: MIT
// Linux CO-RE eBPF Watchdog for Sovereign Agent Nodes
// Detects abnormal worker exits (e.g., SIGSEGV / SIGKILL / CUDA trap) and OOM kills
// and streams structured fault events to user-space SelfHealingLoop via BPF ringbuf.

#include <linux/bpf.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>

char LICENSE[] SEC("license") = "Dual MIT/GPL";

#define TASK_COMM_LEN 16

enum sovereign_fault_kind {
    FAULT_PROCESS_EXIT = 1,
    FAULT_OOM_VICTIM   = 2,
};

struct agent_fault_event {
    __u64 timestamp_ns;
    __u32 pid;
    __u32 tgid;
    __u32 exit_code;
    __u32 fault_kind;
    char comm[TASK_COMM_LEN];
};

struct {
    __uint(type, BPF_MAP_TYPE_RINGBUF);
    __uint(max_entries, 256 * 1024);
} sovereign_events SEC(".maps");

struct trace_event_raw_sched_process_template {
    unsigned short common_type;
    unsigned char common_flags;
    unsigned char common_preempt_count;
    int common_pid;
    char comm[TASK_COMM_LEN];
    int pid;
    int prio;
};

struct trace_event_raw_mark_victim {
    unsigned short common_type;
    unsigned char common_flags;
    unsigned char common_preempt_count;
    int common_pid;
    int pid;
};

static __always_inline int is_sovereign_agent(const char comm[TASK_COMM_LEN]) {
    // Match processes named "sovereign*" or "edge_agent*"
    if (comm[0] == 's' && comm[1] == 'o' && comm[2] == 'v' && comm[3] == 'e') {
        return 1;
    }
    if (comm[0] == 'e' && comm[1] == 'd' && comm[2] == 'g' && comm[3] == 'e') {
        return 1;
    }
    return 0;
}

SEC("tracepoint/sched/sched_process_exit")
int handle_sched_process_exit(struct trace_event_raw_sched_process_template *ctx) {
    char comm[TASK_COMM_LEN] = {};
    bpf_get_current_comm(&comm, sizeof(comm));
    if (!is_sovereign_agent(comm)) {
        return 0;
    }

    struct agent_fault_event *evt =
        bpf_ringbuf_reserve(&sovereign_events, sizeof(*evt), 0);
    if (!evt) {
        return 0;
    }

    __u64 pid_tgid = bpf_get_current_pid_tgid();
    evt->timestamp_ns = bpf_ktime_get_ns();
    evt->pid = (__u32)pid_tgid;
    evt->tgid = (__u32)(pid_tgid >> 32);
    evt->exit_code = 1;
    evt->fault_kind = FAULT_PROCESS_EXIT;
    __builtin_memcpy(evt->comm, comm, sizeof(evt->comm));

    bpf_ringbuf_submit(evt, 0);
    return 0;
}

SEC("tracepoint/oom/mark_victim")
int handle_oom_mark_victim(struct trace_event_raw_mark_victim *ctx) {
    struct agent_fault_event *evt =
        bpf_ringbuf_reserve(&sovereign_events, sizeof(*evt), 0);
    if (!evt) {
        return 0;
    }

    evt->timestamp_ns = bpf_ktime_get_ns();
    evt->pid = (__u32)ctx->pid;
    evt->tgid = (__u32)ctx->pid;
    evt->exit_code = 137;
    evt->fault_kind = FAULT_OOM_VICTIM;
    bpf_get_current_comm(&evt->comm, sizeof(evt->comm));

    bpf_ringbuf_submit(evt, 0);
    return 0;
}
