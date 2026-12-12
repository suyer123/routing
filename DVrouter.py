from router import Router
from packet import Packet
from json import dumps, loads


class DVrouter(Router):
    CEILING = 16

    def __init__(self, addr, heartbeat_time):
        super().__init__(addr)
        self.heartbeat_time = heartbeat_time
        self.pulse_mark = 0
        self.wire_book = {}
        self.peer_offers = {}
        self.cost_book = {addr: 0}
        self.exit_book = {}

    def _announce(self):
        for socket, (peer, _) in self.wire_book.items():
            offer = {target: (self.CEILING if self.exit_book.get(target) == socket else price)
                     for target, price in self.cost_book.items()}
            self.send(socket, Packet(Packet.ROUTING, self.addr, peer, dumps(offer)))

    def _refresh(self):
        fresh_cost = {self.addr: 0}
        fresh_exit = {}
        for socket, (peer, toll) in sorted(self.wire_book.items()):
            offers = dict(self.peer_offers.get(socket, {}))
            offers[peer] = 0
            for target, quote in offers.items():
                proposal = toll + quote
                if target != self.addr and proposal < fresh_cost.get(target, self.CEILING):
                    fresh_cost[target] = proposal
                    fresh_exit[target] = socket
        changed = fresh_cost != self.cost_book or fresh_exit != self.exit_book
        self.cost_book, self.exit_book = fresh_cost, fresh_exit
        return changed

    def handle_packet(self, port, packet):
        if packet.is_traceroute:
            socket = self.exit_book.get(packet.dst_addr)
            if socket is not None:
                self.send(socket, packet)
        elif packet.is_routing and port in self.wire_book:
            if packet.src_addr != self.wire_book[port][0]:
                return
            self.peer_offers[port] = loads(packet.content)
            if self._refresh():
                self._announce()

    def handle_new_link(self, port, endpoint, cost):
        self.wire_book[port] = (endpoint, cost)
        self.peer_offers.pop(port, None)
        self._refresh()
        self._announce()

    def handle_remove_link(self, port):
        self.wire_book.pop(port, None)
        self.peer_offers.pop(port, None)
        self._refresh()
        self._announce()

    def handle_time(self, time_ms):
        if time_ms - self.pulse_mark >= self.heartbeat_time:
            self.pulse_mark = time_ms
            self._announce()

    def __repr__(self):
        return f'DVrouter({self.addr}, costs={self.cost_book}, exits={self.exit_book})'
