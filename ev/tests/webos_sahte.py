"""TV surucusu testleri icin sahteler — hicbiri gercek TV'ye dokunmaz.

SahteIstemci   aiowebostv.WebOsClient'in surucunun kullandigi yuzu (bellekte;
               connect / disconnect / is_connected / tv_state / imlec / IME).
SahteTvSunucusu  yalniz 127.0.0.1'de, rastgele kapida GERCEK websocket
               konusan sahte TV (ana SSAP soketi + imlec soketi): gercek
               aiowebostv istemcisinin kalici oturumla calistigini sinar.
"""
import asyncio
import json
import threading

import aiowebostv
from aiowebostv.models import WebOsTvState


class SahteIstemci:
    """Kaydettigi cagrilar `olaylar` listesinde (ortak; birden cok istemci
    ayni listeye yazabilir). `tv` ortak hal sozlugu: acik, ses, uygulama..."""

    def __init__(self, host, tv, olaylar, baglan_gecikme=0.0, ime_var=True):
        self.host = host
        self.tv = tv
        self.olaylar = olaylar
        self._bagli = False
        self._gecikme = baglan_gecikme
        self._ime_var = ime_var

    async def connect(self):
        self.olaylar.append(("connect", self.host))
        if self._gecikme:
            await asyncio.sleep(self._gecikme)
        if self.tv.get("eslesme_reddi"):
            raise aiowebostv.WebOsTvPairError("reddedildi")
        if not self.tv.get("ulasilir", True):
            raise aiowebostv.WebOsTvConnectionError("ulasilamadi")
        self._bagli = True
        return True

    async def disconnect(self):
        if self._bagli:
            self.olaylar.append(("disconnect", self.host))
        self._bagli = False

    def is_connected(self):
        return self._bagli

    def kop(self):
        """TV agdan dustu / kapandi."""
        self._bagli = False

    @property
    def tv_state(self):
        st = WebOsTvState()
        guc = self.tv.get("guc", "Active")
        st.power_state = {"state": guc}
        st.is_on = guc not in ("Power Off", "Suspend", "Active Standby")
        st.is_screen_on = st.is_on and guc != "Screen Off"
        st.current_app_id = self.tv.get("uygulama", "com.webos.app.home")
        st.volume = self.tv.get("ses", 12)
        st.muted = self.tv.get("sessiz", False)
        st.sound_output = self.tv.get("cikis", "tv_speaker")
        st.apps = {u["id"]: u for u in self.tv.get("uygulamalar", [])}
        st.inputs = {g["appId"]: g for g in self.tv.get("girisler", [])}
        return st

    def _kaydet(self, *olay):
        if not self._bagli:
            raise aiowebostv.WebOsTvCommandError("Not connected")
        self.olaylar.append(olay)

    async def move(self, dx, dy, down=0):
        self._kaydet("move", dx, dy)

    async def click(self):
        self._kaydet("click")

    async def scroll(self, dx, dy):
        self._kaydet("scroll", dx, dy)

    async def button(self, ad):
        self._kaydet("button", ad)

    async def request(self, uri, payload=None):
        if uri.startswith("com.webos.service.ime/") and not self._ime_var:
            raise aiowebostv.WebOsTvCommandError("ime yok")
        self._kaydet("request", uri, payload)
        return {}

    async def volume_up(self):
        self._kaydet("volume_up")

    async def volume_down(self):
        self._kaydet("volume_down")

    async def set_screen_state(self, acik):
        self._kaydet("set_screen_state", acik)

    async def rewind(self):
        self._kaydet("rewind")

    async def fast_forward(self):
        self._kaydet("fast_forward")

    async def get_apps(self):
        return self.tv.get("uygulamalar", [])

    async def launch_app(self, kimlik):
        self._kaydet("launch_app", kimlik)


class SahteTvSunucusu:
    """Yalniz 127.0.0.1. Ana SSAP soketi (hello, kayit, istek/abonelik) +
    imlec soketi; imlec mesajlari `alinan` listesine yazilir."""

    def __init__(self):
        self.alinan = []
        self.baglanti_sayisi = 0
        self.kapi = None
        self._dongu = None
        self._kosucu = None

    async def _ana(self, istek):
        from aiohttp import web
        ws = web.WebSocketResponse()
        await ws.prepare(istek)
        self.baglanti_sayisi += 1
        async for m in ws:
            if m.type != web.WSMsgType.TEXT:
                break
            d = json.loads(m.data)
            t, uid, uri = d.get("type"), d.get("id"), d.get("uri", "")
            if t == "hello":
                await ws.send_json({"type": "hello", "payload": {
                    "deviceOSReleaseVersion": "6.0"}})
            elif t == "register":
                await ws.send_json({"type": "registered", "id": uid,
                                    "payload": {"client-key": "sahte"}})
            elif t == "unsubscribe":
                pass
            else:
                p = {"returnValue": True}
                if t == "subscribe":
                    p["subscribed"] = True
                if uri.endswith("getPointerInputSocket"):
                    p["socketPath"] = "ws://127.0.0.1:%d/isaretci" % self.kapi
                elif uri.endswith("getPowerState"):
                    p["state"] = "Active"
                elif uri.endswith("getForegroundAppInfo"):
                    p["appId"] = "com.webos.app.home"
                    p["foregroundAppInfo"] = []
                elif uri.endswith("getVolume"):
                    p["volumeStatus"] = {"volume": 12, "muteStatus": False}
                elif uri.endswith("listLaunchPoints"):
                    p["launchPoints"] = [{"id": "plex", "title": "Plex"}]
                elif uri.endswith("getExternalInputList"):
                    p["devices"] = []
                elif uri.endswith("getSoundOutput"):
                    p["soundOutput"] = "tv_speaker"
                elif uri.endswith("getStatus"):
                    p["mute"] = False
                await ws.send_json({"type": "response", "id": uid,
                                    "payload": p})
        return ws

    async def _isaretci(self, istek):
        from aiohttp import web
        ws = web.WebSocketResponse()
        await ws.prepare(istek)
        async for m in ws:
            if m.type != web.WSMsgType.TEXT:
                break
            self.alinan.append(m.data)
        return ws

    def baslat(self):
        from aiohttp import web
        hazir = threading.Event()

        def kos():
            self._dongu = asyncio.new_event_loop()
            asyncio.set_event_loop(self._dongu)
            app = web.Application()
            app.router.add_get("/", self._ana)
            app.router.add_get("/isaretci", self._isaretci)
            self._kosucu = web.AppRunner(app, access_log=None)
            self._dongu.run_until_complete(self._kosucu.setup())
            site = web.TCPSite(self._kosucu, "127.0.0.1", 0)
            self._dongu.run_until_complete(site.start())
            self.kapi = site._server.sockets[0].getsockname()[1]
            hazir.set()
            try:
                self._dongu.run_forever()
            finally:
                self._dongu.close()
        threading.Thread(target=kos, daemon=True).start()
        hazir.wait(5)
        return self.kapi

    def durdur(self):
        if self._dongu is None:
            return
        asyncio.run_coroutine_threadsafe(self._kosucu.cleanup(),
                                         self._dongu).result(5)
        self._dongu.call_soon_threadsafe(self._dongu.stop)
