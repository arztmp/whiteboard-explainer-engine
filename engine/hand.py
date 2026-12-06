"""Central photographic hand calibration, in original PNG pixels."""
from PIL import Image

PEN = dict(src='/motor-assets/Kalem_El.png', tip=dict(x=215,y=48), scale=.76, anchorBottom=True)
CARRY = dict(src='/motor-assets/El.png', tip=dict(x=470,y=180), scale=.76)

def configs(public):
    for config, size in ((PEN,(1024,1536)),(CARRY,(941,1672))):
        with Image.open(public/config['src'].lstrip('/')) as im:
            if im.size != size or im.mode != 'RGBA' or im.getchannel('A').getextrema()[0] != 0:
                raise ValueError('Unexpected hand asset: '+config['src'])
    return dict(PEN),dict(CARRY)

def apply_hand_plan(timeline, public, *, scenes=None):
    pen,carry=configs(public)
    timeline['hand']=pen
    timeline['carryHand']=carry
    for scene in timeline['scenes'] if scenes is None else scenes:
        travel=scene.get('penTravel')
        if travel and not travel.get('calibrated'):
            # Legacy .42 was calibrated for a different sprite. New scale is a multiplier.
            travel['scale']=travel.get('scale',.42)/.42
            travel.setdefault('idleExitAfter',3.0)
            travel['lift']=False
            travel['calibrated']=True
            travel.setdefault('edgeTravelSeconds',.65)
    return timeline
