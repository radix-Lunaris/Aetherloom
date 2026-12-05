"""Transient room presence; never used to elect or authorize a Host."""
import threading,time


class SessionPresence:
    """Recent authenticated requests, keyed by server-side session digest."""

    def __init__(self, clock=time.monotonic, ttl=45):
        self.clock,self.ttl=clock,ttl
        self.rows={}
        self.sweep_at=0
        self.lock=threading.Lock()

    def heartbeat(self, digest):
        now=self.clock()
        with self.lock:
            if now>=self.sweep_at:
                self.rows={token:seen for token,seen in self.rows.items() if now-seen<self.ttl}
                self.sweep_at=now+self.ttl
            self.rows[digest]=now

    def active_accounts(self, db, now):
        clock=self.clock()
        with self.lock:
            active=[token for token,seen in self.rows.items() if clock-seen<self.ttl]
        names=set()
        for start in range(0,len(active),250):
            batch=active[start:start+250]
            placeholders=",".join("?" for _ in batch)
            rows=db.execute(f"SELECT DISTINCT actor FROM sessions WHERE expires>? AND token IN ({placeholders})",
                            (now,*batch)).fetchall()
            names.update(row["actor"] for row in rows)
        return names

class Presence:
    def __init__(self,clock=time.monotonic,ttl=45):self.clock,self.ttl=clock,ttl;self.rows={};self.lock=threading.Lock()
    def heartbeat(self,actor,device,room,active=True):
        now=self.clock()
        with self.lock:
            self.rows={key:value for key,value in self.rows.items() if now-value[1]<self.ttl}
            if active:self.rows[actor,device]=(room,now)
            else:self.rows.pop((actor,device),None)
            return len({key[0] for key,value in self.rows.items() if value[0]==room})
