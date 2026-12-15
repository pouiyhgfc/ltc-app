"""Getallen voor het startscherm: wat er op de telefoon nieuw is, wat erheen moet, wat er op de telefoon veranderde.

Tellen kost een paar seconden (telefoon uitlezen, bibliotheek doorlopen), dus het gebeurt op de achtergrond en
wordt 60 seconden onthouden per telefoon. Zolang het nog bezig is: None en bezig=True."""
import threading, time
from kern import telefoonstand as ts

GELDIG = 60


def _tel(ctx):
    from acties.alle import Ophalen, Bijwerken
    nieuw = len(Ophalen()._nieuw(ctx))
    naar = sum(1 for i in Bijwerken()._verschil(ctx) if i["uitkomst"] in ("nieuw", "gewijzigd"))
    from acties.vernieuwen import Vernieuwen
    stand = ts.lees_stand(ctx.cfg["werkmap"], ctx.telefoon.toestel().get("serial"))
    veranderd = None
    if stand is not None:                            # alleen wat de laptop nog niet weerspiegelt (zelfde regel als Vernieuwen)
        veranderd = sum(1 for i in Vernieuwen()._items(ctx)[0] if i["uitkomst"] in Vernieuwen.OPENSTAAND)
    return {"nieuw": nieuw, "naar_telefoon": naar, "telefoon_veranderd": veranderd}


def overzicht(ctx, versie=None):
    """versie: verandert als er een actie klaar is (taak-id + fase); dan wordt er opnieuw geteld."""
    toestel = ctx.telefoon.toestel()
    leeg = {"nieuw": None, "naar_telefoon": None, "telefoon_veranderd": None}
    tel = {k: v for k, v in toestel.items() if k in ("staat", "model", "melding")}
    if toestel["staat"] != "verbonden":
        return {"telefoon": tel, **leeg, "bezig": False}
    c = ctx.__dict__.setdefault("_overzicht", {"lock": threading.Lock(), "serial": None, "t": 0, "v": None, "bezig": False,
                                                "versie": None})
    with c["lock"]:
        if versie != c["versie"]:
            c.update(versie=versie, t=0, v=None)     # er is iets gedaan: getallen zijn oud, opnieuw tellen
        vers = c["serial"] == toestel["serial"] and c["v"] is not None and time.time() - c["t"] < GELDIG
        if not vers and not c["bezig"]:
            c["bezig"] = True
            threading.Thread(target=_bereken, args=(ctx, c, toestel["serial"]), daemon=True).start()
        waarden = c["v"] if c["serial"] == toestel["serial"] and c["v"] is not None else leeg
        return {"telefoon": tel, **waarden, "bezig": c["bezig"] and waarden is leeg}


def _bereken(ctx, c, serial):
    try:
        v = _tel(ctx)
    except Exception:
        v = None                                     # telefoon net eruit e.d.: volgende keer opnieuw
    with c["lock"]:
        c.update(serial=serial, t=time.time(), bezig=False, **({"v": v} if v is not None else {}))
