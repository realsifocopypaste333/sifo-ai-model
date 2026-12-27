#pragma once

#include <condition_variable>
#include <cstddef>
#include <functional>
#include <future>
#include <memory>
#include <mutex>
#include <queue>
#include <stdexcept>
#include <thread>
#include <type_traits>
#include <utility>
#include <vector>

namespace sifo::runtime {

// Bounded worker queue for independent storage and compute jobs. The queue
// applies back-pressure instead of allowing unbounded task accumulation.
class TaskScheduler {
 public:
  TaskScheduler(std::size_t worker_count, std::size_t queue_capacity)
      : capacity_(queue_capacity) {
    if (worker_count == 0 || queue_capacity == 0)
      throw std::invalid_argument("worker count and queue capacity must be positive");
    workers_.reserve(worker_count);
    try {
      for (std::size_t i = 0; i < worker_count; ++i)
        workers_.emplace_back([this] { worker_loop(); });
    } catch (...) {
      shutdown();
      throw;
    }
  }

  TaskScheduler(const TaskScheduler&) = delete;
  TaskScheduler& operator=(const TaskScheduler&) = delete;

  ~TaskScheduler() { shutdown(); }

  template <class Function, class... Args>
  auto submit(Function&& function, Args&&... args)
      -> std::future<typename std::invoke_result<Function, Args...>::type> {
    using Result = typename std::invoke_result<Function, Args...>::type;
    auto task = std::make_shared<std::packaged_task<Result()>>(
        std::bind(std::forward<Function>(function), std::forward<Args>(args)...));
    auto future = task->get_future();
    {
      std::unique_lock<std::mutex> lock(mutex_);
      space_available_.wait(lock, [this] { return stopping_ || queue_.size() < capacity_; });
      if (stopping_) throw std::runtime_error("scheduler is stopping");
      queue_.emplace([task] { (*task)(); });
    }
    work_available_.notify_one();
    return future;
  }

  void shutdown() noexcept {
    {
      std::lock_guard<std::mutex> lock(mutex_);
      if (stopping_ && workers_.empty()) return;
      stopping_ = true;
    }
    work_available_.notify_all();
    space_available_.notify_all();
    for (auto& worker : workers_)
      if (worker.joinable()) worker.join();
    workers_.clear();
  }

  std::size_t pending() const noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    return queue_.size();
  }

 private:
  void worker_loop() noexcept {
    for (;;) {
      std::function<void()> job;
      {
        std::unique_lock<std::mutex> lock(mutex_);
        work_available_.wait(lock, [this] { return stopping_ || !queue_.empty(); });
        if (queue_.empty()) {
          if (stopping_) return;
          continue;
        }
        job = std::move(queue_.front());
        queue_.pop();
      }
      space_available_.notify_one();
      try {
        job();
      } catch (...) {
        // packaged_task captures user exceptions in its future.
      }
    }
  }

  const std::size_t capacity_;
  mutable std::mutex mutex_;
  std::condition_variable work_available_;
  std::condition_variable space_available_;
  std::queue<std::function<void()>> queue_;
  std::vector<std::thread> workers_;
  bool stopping_{false};
};

}  // namespace sifo::runtime
