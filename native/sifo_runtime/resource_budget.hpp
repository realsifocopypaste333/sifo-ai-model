#pragma once

#include <cstddef>
#include <mutex>
#include <stdexcept>
#include <utility>

namespace sifo::runtime {

// A bounded accounting primitive for host/device staging pools. It does not
// allocate memory itself; callers reserve before allocating and release only
// after the associated CPU work or Vulkan fence has completed.
class ResourceBudget {
 public:
  class Reservation {
   public:
    Reservation() = default;
    Reservation(ResourceBudget* owner, std::size_t bytes) noexcept
        : owner_(owner), bytes_(bytes) {}
    Reservation(const Reservation&) = delete;
    Reservation& operator=(const Reservation&) = delete;
    Reservation(Reservation&& other) noexcept
        : owner_(std::exchange(other.owner_, nullptr)),
          bytes_(std::exchange(other.bytes_, 0)) {}
    Reservation& operator=(Reservation&& other) noexcept {
      if (this != &other) {
        reset();
        owner_ = std::exchange(other.owner_, nullptr);
        bytes_ = std::exchange(other.bytes_, 0);
      }
      return *this;
    }
    ~Reservation() { reset(); }

    std::size_t bytes() const noexcept { return bytes_; }
    explicit operator bool() const noexcept { return owner_ != nullptr; }
    void reset() noexcept {
      if (owner_) {
        owner_->release(bytes_);
        owner_ = nullptr;
        bytes_ = 0;
      }
    }

   private:
    ResourceBudget* owner_{nullptr};
    std::size_t bytes_{0};
  };

  explicit ResourceBudget(std::size_t capacity) : capacity_(capacity) {
    if (capacity == 0) throw std::invalid_argument("budget capacity must be positive");
  }

  Reservation try_reserve(std::size_t bytes) {
    if (bytes == 0) return Reservation(this, 0);
    std::lock_guard<std::mutex> lock(mutex_);
    if (bytes > capacity_ - used_) return {};
    used_ += bytes;
    if (used_ > high_water_) high_water_ = used_;
    return Reservation(this, bytes);
  }

  std::size_t capacity() const noexcept { return capacity_; }
  std::size_t used() const noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    return used_;
  }
  std::size_t high_water() const noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    return high_water_;
  }

 private:
  void release(std::size_t bytes) noexcept {
    std::lock_guard<std::mutex> lock(mutex_);
    used_ = bytes <= used_ ? used_ - bytes : 0;
  }

  const std::size_t capacity_;
  mutable std::mutex mutex_;
  std::size_t used_{0};
  std::size_t high_water_{0};
};

}  // namespace sifo::runtime
