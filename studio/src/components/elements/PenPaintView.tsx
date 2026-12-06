import React, {useLayoutEffect, useRef, useState} from 'react';
import {cancelRender, continueRender, delayRender} from 'remotion';
import {computeState, type ElementState} from '../../lib/anim';
import {resolveAsset} from '../../lib/assets';
import type {ImageElement, PathElement} from '../../types';
import type {Ctx, Resolved} from '../../lib/resolve';

const lineCache = new WeakMap<PathElement, {x: number; y: number; at: number}[]>();

function prefix(path: Resolved<PathElement>, amount: number) {
	const full = path.geom.path!;
	let points = lineCache.get(path.el);
	if (!points) {
		let at = 0;
		points = Array.from(path.el.d.matchAll(/[ML](-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)/g),
			([, x, y]) => ({x: Number(x), y: Number(y), at: 0}));
		points.forEach((point, i) => {
			if (i) at += Math.hypot(point.x-points![i-1].x, point.y-points![i-1].y);
			point.at = at;
		});
		lineCache.set(path.el, points);
	}
	const length = full.length * amount;
	const tip = full.exactPointAt(length);
	return 'M' + points.filter((point, i) => i === 0 || point.at < length)
		.map(({x, y}) => `${x} ${y}`).join(' L') + ` L${tip.x} ${tip.y}`;
}


// A glyph pixel belongs to the nearest point of its actual pen route.
// This prevents a wide brush from revealing adjacent, not-yet-written strokes.
type GlyphRoute = {id: string; points: {x:number;y:number;at:number}[]; length:number};
const glyphMaps = new WeakMap<ImageElement, {w:number;h:number;routes:GlyphRoute[];owner:Int32Array;along:Float32Array}>();
// Geodesic ownership: ink travels inside the actual glyph silhouette, not
// across white gaps. Every assigned pixel has an ink-connected path to its seed.
function glyphMap(el:ImageElement, w:number,h:number, area:{x:number;y:number;width:number;height:number}, routes:GlyphRoute[], alpha:Uint8ClampedArray) {
    const cached=glyphMaps.get(el);
    if(cached && cached.w===w && cached.h===h) return cached;
    const n=w*h, owner=new Int32Array(n).fill(-1), along=new Float32Array(n);
    const distance=new Float64Array(n).fill(Infinity);
    const heap:{i:number;d:number}[]=[];
    const push=(i:number,d:number)=>{let k=heap.length;heap.push({i,d});while(k){const p=(k-1)>>1;if(heap[p].d<=d)break;heap[k]=heap[p];k=p;}heap[k]={i,d};};
    const pop=()=>{const top=heap[0],last=heap.pop()!;if(heap.length){let k=0;while(2*k+1<heap.length){let c=2*k+1;if(c+1<heap.length&&heap[c+1].d<heap[c].d)c++;if(heap[c].d>=last.d)break;heap[k]=heap[c];k=c;}heap[k]=last;}return top;};
    const seed=(i:number,j:number,t:number,d:number)=>{if(d>=distance[i])return;distance[i]=d;owner[i]=j;along[i]=t;push(i,d);};
    const sx=w/area.width,sy=h/area.height;
    routes.forEach((route,j)=>{
        for(let k=1;k<route.points.length;k++){
            const a=route.points[k-1],b=route.points[k];
            const steps=Math.max(1,Math.ceil(2*Math.hypot((b.x-a.x)*sx,(b.y-a.y)*sy)));
            for(let q=0;q<=steps;q++){
                const u=q/steps,x=(a.x+u*(b.x-a.x)-area.x)*sx-.5,y=(a.y+u*(b.y-a.y)-area.y)*sy-.5;
                let best=Infinity,idx=-1;
                // Snap only to nearby actual ink, never across an empty glyph gap.
                for(let yy=Math.max(0,Math.floor(y)-2);yy<=Math.min(h-1,Math.ceil(y)+2);yy++)for(let xx=Math.max(0,Math.floor(x)-2);xx<=Math.min(w-1,Math.ceil(x)+2);xx++){
                    const i=yy*w+xx,d=Math.hypot(xx-x,yy-y);if(alpha[4*i+3]&&d<best){best=d;idx=i;}
                }
                if(idx>=0)seed(idx,j,route.length?(a.at+u*(b.at-a.at))/route.length:0,best);
            }
        }
    });
    const flood=()=>{while(heap.length){const {i,d}=pop();if(d!==distance[i])continue;const x=i%w,y=Math.floor(i/w);for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){
        if(!dx&&!dy)continue;const xx=x+dx,yy=y+dy;if(xx<0||xx>=w||yy<0||yy>=h)continue;const v=yy*w+xx;if(!alpha[4*v+3])continue;
        seed(v,owner[i],along[i],d+Math.hypot(dx,dy));
    }}};
    flood();
    // Isolated ink (e.g. a dot) is assigned to the nearest actual route,
    // then propagated within that component, never revealed at glyph completion.
    for(let i=0;i<n;i++)if(alpha[4*i+3]&&owner[i]<0){
        const x=area.x+(i%w+.5)/sx,y=area.y+(Math.floor(i/w)+.5)/sy;
        let best=Infinity,jBest=-1,tBest=0;
        routes.forEach((route,j)=>{for(let k=1;k<route.points.length;k++){const a=route.points[k-1],b=route.points[k],dx=b.x-a.x,dy=b.y-a.y,dd=dx*dx+dy*dy;const u=dd?Math.max(0,Math.min(1,((x-a.x)*dx+(y-a.y)*dy)/dd)):0;const d=Math.hypot(x-a.x-u*dx,y-a.y-u*dy);if(d<best){best=d;jBest=j;tBest=route.length?(a.at+u*(b.at-a.at))/route.length:0;}}});
        if(jBest>=0){seed(i,jBest,tBest,0);flood();}
    }
    const result={w,h,routes,owner,along};glyphMaps.set(el,result);return result;
}

export const PenPaintView: React.FC<{
	r: Resolved<ImageElement>;
	ctx: Ctx;
	t: number;
	items: {r: Resolved; state: ElementState}[];
}> = ({r, ctx, t, items}) => {
	const {box, anchor} = r.geom;
	const area = {x: anchor.x + box.ox, y: anchor.y + box.oy, width: box.w, height: box.h};
	const isGlyph = /-glyph-\d+$/.test(r.el.id) && /\.svg$/i.test(r.el.src);
    const glyphPaths = isGlyph ? items.filter(({r:path})=>path.el.type==='path' && path.el.paintFor?.imageId===r.el.id).sort((a,b)=>a.r.enterAt-b.r.enterAt) : [];
    const strokes = items.flatMap(({r: path, state}) => {
		if (path.el.type !== 'path' || path.el.paintFor?.imageId !== r.el.id || !state.visible) return [];
		// Only font glyph masks: keep ink behind the pen by two output frames.
        // Raster illustration painting retains the approved timing.
        const glyph = /-glyph-\d+$/.test(r.el.id) && /\.svg$/i.test(r.el.src);
        const inkState = glyph ? computeState(path, t - 2 / ctx.fps, ctx.fps) : state;
        if (!inkState.visible) return [];
        const raw = inkState.draw ?? 1;
		// Keep the active mask behind the physical tip by half the brush width.
        const length = path.geom.path?.length ?? 0;
        const margin = (path.el.strokeWidth ?? 1) * .55;
        const p = raw < 1 ? Math.max(0, raw - margin / Math.max(1, length)) : raw;
		if (p <= 0) return [];
		return [{
			id: path.el.id,
			phase: path.el.paintFor.phase,
            partial: p < 1,
			stroke: path.el.stroke ?? "#222B39",
			props: {
				d: p < 1 ? prefix(path as Resolved<PathElement>, p) : path.el.d, strokeWidth: path.el.strokeWidth, fill: 'none',
				strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const,
			},
		}];
	});
	const url = resolveAsset(ctx.videoId, r.el.src);
	const output = useRef<HTMLCanvasElement>(null);
	const buffers = useRef<{source: HTMLImageElement; mask: HTMLCanvasElement; ink: HTMLCanvasElement; raster: HTMLCanvasElement} | null>(null);
	const [source, setSource] = useState<HTMLImageElement | null>(null);
	const [handle] = useState(() => delayRender(`paint source ${url}`));
	useLayoutEffect(() => {
		let mounted = true;
		const image = new Image();
		image.src = url;
		image.decode().then(() => {
			if (mounted) setSource(image);
		}).catch(error => {
			if (mounted) cancelRender(error);
		});
		return () => { mounted = false; continueRender(handle); };
	}, [url, handle]);

	const pixelWidth = Math.round(box.w);
	const pixelHeight = Math.round(box.h);
	useLayoutEffect(() => {
		const canvas = output.current;
		if (!source || !canvas) return;
		if (!buffers.current || buffers.current.source !== source || buffers.current.mask.width !== canvas.width || buffers.current.mask.height !== canvas.height) {
			const layer = () => Object.assign(document.createElement('canvas'), {width:canvas.width, height:canvas.height});
			buffers.current = {source, mask:layer(), ink:layer(), raster:layer()};
			buffers.current.raster.getContext('2d')!.drawImage(source, 0, 0, canvas.width, canvas.height);
		}
		const {mask, ink, raster} = buffers.current;
		const colorCtx = mask.getContext('2d')!;
		const inkCtx = ink.getContext('2d')!;
		const visible = canvas.getContext('2d')!;
		const clear = (surface: CanvasRenderingContext2D) => {
			surface.resetTransform();
			surface.globalCompositeOperation = 'source-over';
			surface.clearRect(0,0,canvas.width,canvas.height);
		};
		clear(visible);
		clear(colorCtx);
		clear(inkCtx);
		for (const layer of [colorCtx, inkCtx]) {
			layer.scale(canvas.width/box.w,canvas.height/box.h);
			layer.translate(-area.x,-area.y);
			layer.lineCap = 'round';
			layer.lineJoin = 'round';
		}
		for (const stroke of strokes) {
			const layer = stroke.phase === 'color' ? colorCtx : inkCtx;
			layer.strokeStyle = stroke.phase === 'color' ? '#fff' : stroke.stroke;
			layer.lineWidth = stroke.props.strokeWidth!;
            layer.lineCap = stroke.partial ? 'butt' : 'round';
			layer.stroke(new Path2D(stroke.props.d));
		}
        if (isGlyph && glyphPaths.length) {
            const routes:GlyphRoute[]=glyphPaths.map(({r:path})=>{
                const el=path.el as PathElement;
                let at=0;
                const points=Array.from(el.d.matchAll(/[ML](-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)/g),([,x,y])=>({x:Number(x),y:Number(y),at:0}));
                points.forEach((p,i)=>{if(i)at+=Math.hypot(p.x-points[i-1].x,p.y-points[i-1].y);p.at=at;});
                return {id:el.id,points,length:at};
            });
            const map=glyphMap(r.el,canvas.width,canvas.height,area,routes,raster.getContext('2d')!.getImageData(0,0,canvas.width,canvas.height).data);
            const progress=glyphPaths.map(({r:path})=>{
                const state=computeState(path,t,ctx.fps);
                return state.visible ? (state.draw??1) : -1;
            });
            const pixels=colorCtx.createImageData(canvas.width,canvas.height);
            for(let i=0;i<map.owner.length;i++) {
                const j=map.owner[i];
                if(j>=0 && progress[j]>0 && map.along[i]<=progress[j]) pixels.data[i*4+3]=255;
            }
            colorCtx.resetTransform();colorCtx.clearRect(0,0,canvas.width,canvas.height);colorCtx.putImageData(pixels,0,0);
        }
		visible.drawImage(raster,0,0);
		visible.globalCompositeOperation = 'destination-in';
		visible.drawImage(mask,0,0);
		inkCtx.resetTransform();
		inkCtx.globalCompositeOperation = 'destination-out';
		inkCtx.drawImage(mask,0,0);
		visible.globalCompositeOperation = 'source-over';
		visible.drawImage(ink,0,0);
		continueRender(handle);
	});

	const position = {position:'absolute' as const, left:box.ox, top:box.oy};
	return (
		<>
			<canvas ref={output} data-painted-source={url} width={pixelWidth} height={pixelHeight}
				style={{...position,width:box.w,height:box.h}} />
			<svg data-pen-paint={r.el.id} width={box.w} height={box.h}
				viewBox={`${area.x} ${area.y} ${area.width} ${area.height}`}
				style={{...position, visibility:'hidden'}} aria-hidden="true">
				{strokes.map(path => <path key={path.id} data-color-route={path.phase === 'color' ? path.id : undefined}
					data-ink-route={path.phase !== 'color' ? path.id : undefined} {...path.props} />)}
			</svg>
		</>
	);
};
