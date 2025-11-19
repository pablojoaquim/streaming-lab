# server.py
import asyncio
import json
from aiohttp import web, WSMsgType

routes = web.RouteTableDef()
ROOMS = {}  # room_name -> {client_id: websocket}

async def index(request):
    return web.FileResponse('static/index.html')

@routes.get('/ws')
async def websocket_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    client_id = None
    room = None

    async for msg in ws:
        if msg.type == WSMsgType.TEXT:
            data = json.loads(msg.data)
            typ = data.get('type')
            if typ == 'join':
                room = data['room']
                client_id = data['client_id']
                ROOMS.setdefault(room, {})[client_id] = ws
                # notify existing peers that a new client joined
                for pid, pws in ROOMS[room].items():
                    if pid != client_id:
                        await pws.send_json({
                            'type': 'new-peer',
                            'client_id': client_id
                        })
                # send list of existing peers to newcomer
                existing = [pid for pid in ROOMS[room] if pid != client_id]
                await ws.send_json({'type': 'peers', 'peers': existing})
            elif typ in ('offer', 'answer', 'ice'):
                target = data['target']   # target client_id
                room = data['room']
                if room in ROOMS and target in ROOMS[room]:
                    await ROOMS[room][target].send_json(data)
        elif msg.type == WSMsgType.ERROR:
            print('ws connection closed with exception', ws.exception())

    # cleanup on disconnect
    if room and client_id and room in ROOMS:
        ROOMS[room].pop(client_id, None)
        # notify remaining peers
        for p in ROOMS.get(room, {}).values():
            await p.send_json({'type': 'peer-left', 'client_id': client_id})

    return ws

app = web.Application()
app.add_routes(routes)  # register all routes decorated with @routes.get(...)
app.router.add_static('/static', 'static')  # serve static files
app.router.add_get('/', index)  # serve index.html at root

if __name__ == '__main__':
    web.run_app(app, port=8080)
