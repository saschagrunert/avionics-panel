# Aircraft

A cheat sheet for each ready profile: the panel in the middle and what every key and knob does in that
aircraft around it. ⇧ is a function after a tap on SHIFT (the amber legends), and "does nothing" marks a
control the profile sends nothing for: the aircraft lacks it, or the profile does not know the aircraft's own
(the dimmers, mostly), so it is free for a mapping of your own. The words are written from the profiles and
[Mapping](../mapping.md), and a test keeps "does nothing" to exactly the controls a profile leaves unmapped;
`python3 -m mobiflight --sheets docs/using/aircraft` draws the sheets. Opened on their own, the sheets fill
the browser window; printed, they are A4 in landscape.

## By avionics

For any aircraft with these avionics, the sim's own among them:

| Avionics | Cheat sheet | For example |
| --- | --- | --- |
| G1000 NXi with the GFC 700 | [G1000 NXi](g1000.md) | Cessna 172 Skyhawk G1000 |
| G3X Touch with the GFC 500 | [GFC 500 and G3X Touch](g3x.md) | CubCrafters XCub, Draco X |
| GNS 530/430 with the KAP 140 | [GNS 530/430](gns.md) | Cessna 172 Skyhawk Classic; KX 155/165 radios without a GNS |
| TDS GTN 750Xi/650Xi with the KAP 140 | [TDS GTN](gtn.md) | Cessna 172 Skyhawk Classic with TDS's GTNs |

## Third-party aircraft

Profiles made for one aircraft, its own avionics and lighting:

| Aircraft | Cheat sheet | Avionics |
| --- | --- | --- |
| Black Square Bonanza | [Black Square Bonanza](black-square-bonanza.md) | KFC 150 and KAS 297B, every avionics selection of its tablet |
| Carenado C182T | [Carenado C182T](carenado-c182t.md) | G1000 NXi with the KAP 140 |
| COWS DA40 | [COWS DA40](cows-da40.md) | G1000 NXi with its GFC 700 |

How to install a profile: [Mapping](../mapping.md#generated-profiles). Profiles for the Octavi IFR-1, begun
from these, with their cheat sheets: [ifr1-mobiflight][ifr1]. What each control is meant for on any aircraft:
[Controls](../controls.md).

[ifr1]: https://github.com/saschagrunert/ifr1-mobiflight
