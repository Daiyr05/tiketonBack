package org.example.lateticket.repository;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.example.lateticket.entity.Ticket;
import org.example.lateticket.entity.enums.TicketStatus;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface TicketRepository extends JpaRepository<Ticket, Long> {
    Optional<Ticket> findByTicketCode(String ticketCode);
    List<Ticket> findByOrderId(Long orderId);
    List<Ticket> findByEventId(Long eventId);
    List<Ticket> findByAttendeeId(Long attendeeId);
    long countByEventIdAndStatus(Long eventId, TicketStatus status);

    /** SELECT ... FOR UPDATE so two gates scanning the same ticket can't both admit it. */
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select t from Ticket t where t.ticketCode = :code")
    Optional<Ticket> lockByTicketCode(@Param("code") String code);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select t from Ticket t where t.id = :id")
    Optional<Ticket> lockById(@Param("id") Long id);
}