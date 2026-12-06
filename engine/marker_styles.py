"""Approved compact native centerline style."""
from .font_pen import FontPen, ROUTES
from .formula_write import FormulaPen
from .font_pen_symbols import authored_routes
from .handwriting import GLYPHS
from .stroke_plan import polyline

class MarkerStyle(FormulaPen):
    def __init__(self, style, color='#2c3e50', weight=500, math=False, spacing=.85, fallback_dir=None):
        self.style,self.color,self.weight,self.math=style,color,weight,math
        self.spacing,self.fallback_dir=spacing,fallback_dir
        self.factory=lambda c: MarkerStyle(style,c,weight,math,spacing,fallback_dir)
    def _layout(self, expr, size):
        if not isinstance(expr,str): return super()._layout(expr,size)
        items=[]; x=0
        for ch in expr:
            if ch==' ': x+=size*.32; continue
            if ch=='=': routes=[[(5,50),(58,50)],[(5,72),(58,72)]]; advance=68
            elif ch in GLYPHS: routes=authored_routes(ch); advance=GLYPHS[ch][0]+8
            elif ch in ROUTES:
                routes=[[(u*55, v*90+10) for u,v in r] for r in ROUTES[ch]]; advance=65
            else:
                try: routes=authored_routes(ch)
                except ValueError:
                    if not self.math: raise
                    item,advance=self._fallback(ch,size,x)
                    items.append(item); x+=advance; continue
                advance=max(u for r in routes for u,v in r)+12
            slant,stretch,thick={'upright':(0,1,.047),'handwritten':(.19,.96,.052),'compact':(.07,.82,.063)}[self.style]
            if self.math: slant*=.35
            width=size*thick*(self.weight/500)**.65
            def point(u,v): return (x+size*(u*stretch+slant*(100-v))/100,size*(v-100)/100)
            paths=[polyline([point(u,v) for u,v in r],width,color=self.color) for r in routes]
            coords=[point(u,v) for r in routes for u,v in r]; xx,yy=zip(*coords)
            items.append((ch,None,(min(xx),min(yy),max(xx)-min(xx),max(yy)-min(yy)),paths))
            x+=size*(advance-max(0,advance-max(u for r in routes for u,v in r))*(1-self.spacing))*stretch/100
        return items,x

    def _fallback(self,ch,size,x):
        from pathlib import Path
        from fontTools.ttLib import TTFont
        from fontTools.pens.boundsPen import BoundsPen
        from fontTools.pens.svgPathPen import SVGPathPen
        from xml.sax.saxutils import quoteattr
        candidates=list(Path(self.fallback_dir).glob('*.ttf')) if self.fallback_dir else []
        candidates+=list(Path('/usr/share/fonts/truetype/dejavu').glob('*.ttf'))
        for path in candidates:
            with TTFont(path) as font:
                name=font.getBestCmap().get(ord(ch))
                if not name: continue
                gs=font.getGlyphSet(); bp=BoundsPen(gs); gs[name].draw(bp)
                if not bp.bounds: continue
                l,b,r,t=bp.bounds; w,h=r-l,t-b
                if w<=0 or h<=0: continue
                p=SVGPathPen(gs); gs[name].draw(p); scale=size/font['head'].unitsPerEm
                box=(x+l*scale,-t*scale,w*scale,h*scale)
                svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><path transform="matrix(1 0 0 -1 {-l} {t})" fill={quoteattr(self.color)} d="{p.getCommands()}"/></svg>'
                # Timing placeholder is replaced by a fade image before rendering.
                route=polyline([(box[0],box[1]),(box[0]+box[2],box[1])],size*.04,color=self.color)
                return (ch,svg,box,[route]),max(gs[name].width*scale,box[2]+size*.08)
        raise ValueError(f'No fallback glyph for {ch!r} (U+{ord(ch):04X})')
