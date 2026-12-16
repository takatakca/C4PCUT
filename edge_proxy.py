"""Loopback-published TCP front for an editor container with no outbound network.

Used by compose.egress.yaml: the editor (and every FFmpeg child it starts)
sits on an internal Docker network with no route out; this process is the
only thing attached to both that network and the published port. It
forwards bytes and never parses or stores media.
"""
import asyncio
import os
import re

MAX_CONNECTIONS=64
TARGET=re.compile(r"((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*):([0-9]{1,5})\Z")

def target(value=None):
    value=os.environ.get("C4PCUT_EDGE_TARGET","c4pcut:8765") if value is None else value
    match=TARGET.match(value) if isinstance(value,str) else None
    if not match or not 0<int(match.group(2))<65536:raise ValueError("Invalid C4PCUT_EDGE_TARGET")
    return match.group(1),int(match.group(2))

async def _copy(reader,writer):
    while True:
        data=await reader.read(65536)
        if not data:return
        writer.write(data)
        await writer.drain()

async def _close(writer):
    try:
        writer.close()
        await writer.wait_closed()
    except (OSError,asyncio.CancelledError):
        pass

async def _handle(client_reader,client_writer,host,port,active):
    if len(active)>=MAX_CONNECTIONS:
        await _close(client_writer);return
    task=asyncio.current_task();active.add(task)
    upstream_writer=None
    try:
        upstream_reader,upstream_writer=await asyncio.wait_for(asyncio.open_connection(host,port),5)
        up=asyncio.ensure_future(_copy(client_reader,upstream_writer))
        down=asyncio.ensure_future(_copy(upstream_reader,client_writer))
        try:
            done,_=await asyncio.wait({up,down},return_when=asyncio.FIRST_COMPLETED)
            if up in done and not down.done() and up.exception() is None:
                # Client finished sending; let the response complete.
                if upstream_writer.can_write_eof():upstream_writer.write_eof()
                await asyncio.wait({down})
        finally:
            for item in (up,down):
                if not item.done():item.cancel()
            await asyncio.gather(up,down,return_exceptions=True)
    except (OSError,asyncio.TimeoutError):
        pass
    finally:
        active.discard(task)
        if upstream_writer is not None:await _close(upstream_writer)
        await _close(client_writer)

async def serve(listen_host,listen_port,host,port):
    active=set()
    return await asyncio.start_server(lambda r,w:_handle(r,w,host,port,active),listen_host,listen_port)

async def _main():
    host,port=target()
    server=await serve("0.0.0.0",8765,host,port)
    print(f"C4PCUT edge: forwarding to {host}:{port}",flush=True)
    async with server:
        await server.serve_forever()

if __name__=="__main__":
    try:
        asyncio.run(_main())
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    except KeyboardInterrupt:
        pass
