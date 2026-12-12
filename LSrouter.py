from router import Router
from packet import Packet
from json import dumps, loads
from heapq import heappush, heappop


class LSrouter(Router):
    def __init__(self, addr, heartbeat_time):
        super().__init__(addr)
        self.heartbeat_time = heartbeat_time
        self.pulse_mark = 0
        self.wire_book = {}
        self.map_archive = {}
        self.revision = 0
        self.exit_book = {}

    def _scatter(self, origin, revision, branches, excluded=None):
        payload = dumps([origin, revision, branches])
        for socket, (peer, _) in self.wire_book.items():
            if socket != excluded:
                self.send(socket, Packet(Packet.ROUTING, self.addr, peer, payload))

    def _publish(self):
        self.revision += 1
        branches = {}
        for peer, toll in self.wire_book.values():
            branches[peer] = min(toll, branches.get(peer, float('inf')))
        self.map_archive[self.addr] = (self.revision, branches)
        self._chart()
        self._scatter(self.addr, self.revision, branches)

    def _chart(self):
        best_price = {self.addr: 0}
        first_socket = {}
        frontier = [(0, self.addr)]
        while frontier:
            spent, waypoint = heappop(frontier)
            if spent != best_price[waypoint]:
                continue
            if waypoint == self.addr:
                edges = [(peer, toll, socket) for socket, (peer, toll) in self.wire_book.items()]
            else:
                edges = [(peer, toll, first_socket[waypoint])
                         for peer, toll in self.map_archive.get(waypoint, (0, {}))[1].items()]
            for peer, toll, socket in edges:
                proposal = spent + toll
                if proposal < best_price.get(peer, float('inf')):
                    best_price[peer] = proposal
                    first_socket[peer] = socket
                    heappush(frontier, (proposal, peer))
        self.exit_book = first_socket

    def handle_packet(self, port, packet):
        if packet.is_traceroute:
            socket = self.exit_book.get(packet.dst_addr)
            if socket is not None:
                self.send(socket, packet)
        elif packet.is_routing and port in self.wire_book:
            origin, revision, branches = loads(packet.content)
            if origin == self.addr or revision <= self.map_archive.get(origin, (-1, {}))[0]:
                return
            self.map_archive[origin] = (revision, branches)
            self._chart()
            self._scatter(origin, revision, branches, port)

    def handle_new_link(self, port, endpoint, cost):
        self.wire_book[port] = (endpoint, cost)
        self._publish()
        for origin, (revision, branches) in self.map_archive.items():
            if origin != self.addr:
                payload = dumps([origin, revision, branches])
                self.send(port, Packet(Packet.ROUTING, self.addr, endpoint, payload))

    def handle_remove_link(self, port):
        self.wire_book.pop(port, None)
        self._publish()

    def handle_time(self, time_ms):
        if time_ms - self.pulse_mark >= self.heartbeat_time:
            self.pulse_mark = time_ms
            self._publish()

    def __repr__(self):
        return f'LSrouter({self.addr}, exits={self.exit_book})'
