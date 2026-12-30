"""Byte mapping contract with local mock output; physical SPI needs teacher data."""
from dataclasses import dataclass
from pathlib import Path
import json,os
import yaml

@dataclass(frozen=True)
class MappedCommand:
    decision: str
    reason: str
    payload: bytes = b''
    owner_token: tuple | None = None

class CommandMapper:
    def __init__(self,path):
        self.protocol=yaml.safe_load(Path(path).read_text())
        if not isinstance(self.protocol,dict):raise ValueError('Protocol mapping required')
    def map(self,gesture,*,owner_token,ownership_allowed):
        if self.protocol.get('status')!='CONFIGURED':return MappedCommand('DENY','NOT_CONFIGURED')
        if ownership_allowed is not True or owner_token is None:return MappedCommand('DENY','OWNER_NOT_AUTHORIZED')
        # Team adapter must translate the supplied teacher table into these two
        # maps. No byte value, pin, SPI packet/header/STOP is supplied by us.
        mappings=self.protocol.get('gestures');commands=self.protocol.get('commands')
        if not isinstance(mappings,dict) or not isinstance(commands,dict):raise ValueError('Configured protocol needs reviewed gesture->key and key->byte-list maps')
        key=mappings.get(gesture);values=commands.get(key)
        if not isinstance(values,list) or not values or any(type(v) is not int or not 0<=v<=255 for v in values):
            return MappedCommand('DENY','UNKNOWN_GESTURE_OR_INVALID_BYTES')
        return MappedCommand('ALLOW','REVIEWED_MAPPING',bytes(values),owner_token)

class MockTransport:
    def __init__(self,path):
        path=Path(path);path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.file=os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w')
    def send(self,command,*,current_owner_token,now_ms):
        if (not isinstance(command,MappedCommand) or command.decision!='ALLOW' or not command.payload
                or command.owner_token!=current_owner_token or current_owner_token is None
                or len(current_owner_token)!=4 or type(now_ms) is not int
                or type(current_owner_token[3]) is not int or now_ms>=current_owner_token[3]):
            return False
        self.file.write(json.dumps(dict(scope='MOCK_ONLY_NO_SPI',timestamp_ms=now_ms,
            owner=list(command.owner_token),payload_hex=command.payload.hex()))+'\n');self.file.flush();return True
    def close(self):self.file.close()
