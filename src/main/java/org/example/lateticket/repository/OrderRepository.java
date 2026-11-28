package org.example.lateticket.repository;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.example.lateticket.entity.Order;
import org.example.lateticket.entity.enums.OrderStatus;
import org.springframework.data.jpa.repository.JpaRepository;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

public interface OrderRepository extends JpaRepository<Order, Long> {
    List<Order> findByAttendeeId(Long attendeeId);
    List<Order> findByEventId(Long eventId);
    List<Order> findByEventIdAndStatus(Long eventId, OrderStatus status);
    long countByEventIdAndStatus(Long eventId, OrderStatus status);
    List<Order> findAllByOrderByCreatedAtDesc();
    List<Order> findByCreatedAtBetween(LocalDateTime from, LocalDateTime to);

    /** SELECT ... FOR UPDATE: serializes pay / cancel / refund of the same order. */
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select o from Order o where o.id = :id")
    Optional<Order> lockById(@Param("id") Long id);
}