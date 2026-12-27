#include "sifo_runtime/resource_budget.hpp"
#include "sifo_runtime/task_scheduler.hpp"

#include <atomic>
#include <cassert>
#include <stdexcept>
#include <vector>

int main() {
  using sifo::runtime::ResourceBudget;
  using sifo::runtime::TaskScheduler;

  ResourceBudget budget(1024);
  auto first = budget.try_reserve(768);
  assert(first && budget.used() == 768);
  auto rejected = budget.try_reserve(257);
  assert(!rejected && budget.used() == 768);
  {
    auto second = budget.try_reserve(256);
    assert(second && budget.used() == 1024);
    assert(budget.high_water() == 1024);
  }
  assert(budget.used() == 768);
  first.reset();
  assert(budget.used() == 0);

  TaskScheduler scheduler(2, 4);
  std::atomic<int> total{0};
  std::vector<std::future<int>> results;
  for (int i = 0; i < 20; ++i) {
    results.emplace_back(scheduler.submit([&total, i] {
      total.fetch_add(i, std::memory_order_relaxed);
      return i * i;
    }));
  }
  for (int i = 0; i < 20; ++i) assert(results[i].get() == i * i);
  assert(total.load(std::memory_order_relaxed) == 190);

  auto failed = scheduler.submit([]() -> int { throw std::runtime_error("expected"); });
  bool propagated = false;
  try {
    (void)failed.get();
  } catch (const std::runtime_error&) {
    propagated = true;
  }
  assert(propagated);
  scheduler.shutdown();
  return 0;
}
