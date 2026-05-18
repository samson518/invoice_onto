from dataclasses import dataclass


@dataclass
class ContainerInfo:
    container_id: str
    addr: str
    secret: str
    thread_id: str
    user_id: str = "default"
    network_id: str = ""
    status: str = "active"
