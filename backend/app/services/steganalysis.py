"""Byte-structure and spatial LSB steganalysis; no payload decoding is attempted."""
import math
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, UnidentifiedImageError

from app.schemas.investigation import SteganalysisResponse

ANALYSIS_TYPE = "structural-spatial-steganalysis-v1"
METHOD_VERSION = "1.0"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_KNOWN_CHUNKS = {b"IHDR",b"PLTE",b"IDAT",b"IEND",b"tRNS",b"cHRM",b"gAMA",b"iCCP",b"sBIT",b"sRGB",b"bKGD",b"hIST",b"tEXt",b"zTXt",b"iTXt",b"pHYs",b"sPLT",b"eXIf",b"tIME",b"acTL",b"fcTL",b"fdAT",b"cICP",b"mDCv",b"cLLi"}


class SteganalysisError(RuntimeError):
    pass


def _entropy(data: bytes) -> Optional[float]:
    if not data: return None
    counts=np.bincount(np.frombuffer(data,dtype=np.uint8),minlength=256).astype(np.float64)
    p=counts[counts>0]/len(data)
    return round(float(-(p*np.log2(p)).sum()),5)


def _png_structure(data: bytes) -> dict:
    pos=8; chunks=[]; unknown=[]; unknown_critical=[]; large_metadata=[]; end=None; malformed=False; crc_errors=[]
    # Parse chunks using declared lengths and CRC bytes; stop only at a valid structural IEND boundary.
    if not data.startswith(PNG_SIGNATURE): return {"trailing_bytes":0,"trailing_entropy_bits_per_byte":None,"chunk_count":0,"unknown_chunks":[],"unknown_critical_chunks":[],"large_metadata_chunks":[],"chunk_crc_errors":[],"iend_found":False,"malformed_chunk_stream":True}
    pos=len(PNG_SIGNATURE)
    while pos+12 <= len(data):
        length=int.from_bytes(data[pos:pos+4],"big"); kind=data[pos+4:pos+8]
        if length > len(data)-pos-12: malformed=True; break
        chunks.append((kind,length))
        payload=data[pos+8:pos+8+length]
        expected_crc=int.from_bytes(data[pos+8+length:pos+12+length],"big")
        if (zlib.crc32(kind+payload)&0xffffffff) != expected_crc: crc_errors.append(kind.decode("ascii","replace"))
        if kind not in PNG_KNOWN_CHUNKS:
            unknown.append(kind.decode("ascii","replace"))
            if not kind or not (kind[0] & 0x20): unknown_critical.append(kind.decode("ascii","replace"))
        if kind in {b"tEXt",b"zTXt",b"iTXt",b"iCCP",b"eXIf"} and length > 256*1024: large_metadata.append({"chunk":kind.decode("ascii","replace"),"bytes":length})
        pos += length+12
        if kind == b"IEND": end=pos; break
    trailing=data[end:] if end is not None else b""
    return {"trailing_bytes":len(trailing),"trailing_entropy_bits_per_byte":_entropy(trailing),"chunk_count":len(chunks),
            "unknown_chunks":unknown,"unknown_critical_chunks":unknown_critical,"large_metadata_chunks":large_metadata,"chunk_crc_errors":crc_errors,
            "iend_found":end is not None,"malformed_chunk_stream":malformed}


def _structure(path: Path, data: bytes, fmt: str) -> dict:
    if fmt == "JPEG":
        marker=data.find(b"\xff\xd9",2); tail=data[marker+2:] if marker >= 0 else b""
        return {"eof_marker":"JPEG EOI","eof_marker_found":marker>=0,"trailing_bytes":len(tail),"trailing_entropy_bits_per_byte":_entropy(tail),
                "unknown_critical_chunks":[],"large_metadata_chunks":[],"chunk_crc_errors":[],"malformed_container":marker<0}
    if fmt == "PNG":
        result=_png_structure(data)
        return {"eof_marker":"PNG IEND","eof_marker_found":result.pop("iend_found"),"malformed_container":result.pop("malformed_chunk_stream"),**result}
    # WebP's RIFF size field is bytes following the size field; account for file padding.
    declared=int.from_bytes(data[4:8],"little")+8 if len(data)>=12 and data[:4]==b"RIFF" and data[8:12]==b"WEBP" else 0
    trailing=data[declared:] if declared and declared <= len(data) else b""
    return {"eof_marker":"RIFF declared container end","eof_marker_found":declared>0,"declared_container_bytes":declared,
            "actual_file_bytes":len(data),"trailing_bytes":len(trailing),"trailing_entropy_bits_per_byte":_entropy(trailing),
            "unknown_critical_chunks":[],"large_metadata_chunks":[],"chunk_crc_errors":[],"malformed_container":not declared or declared>len(data)}


def _webp_is_lossless(data: bytes) -> bool:
    if len(data)<12 or data[:4]!=b"RIFF" or data[8:12]!=b"WEBP": return False
    limit=min(len(data),int.from_bytes(data[4:8],"little")+8); pos=12
    while pos+8<=limit:
        kind=data[pos:pos+4]; size=int.from_bytes(data[pos+4:pos+8],"little")
        if kind==b"VP8L": return True
        pos += 8+size+(size&1)
    return False


def _gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma, used for chi-square survival probability."""
    if x <= 0: return 1.0
    gln=math.lgamma(a)
    if x < a+1:
        ap=a; summ=term=1.0/a
        for _ in range(10000):
            ap+=1; term*=x/ap; summ+=term
            if abs(term)<abs(summ)*1e-14: break
        return max(0.0,min(1.0,1-summ*math.exp(-x+a*math.log(x)-gln)))
    b=x+1-a; c=1e300; d=1/max(b,1e-300); h=d
    for i in range(1,10000):
        an=-i*(i-a); b+=2; d=an*d+b
        if abs(d)<1e-300:d=1e-300
        c=b+an/c
        if abs(c)<1e-300:c=1e-300
        d=1/d; delta=d*c; h*=delta
        if abs(delta-1)<1e-14:break
    return max(0.0,min(1.0,math.exp(-x+a*math.log(x)-gln)*h))


def _lsb_statistics(rgb: np.ndarray, lossy: bool) -> dict:
    values=rgb.reshape(-1).astype(np.uint8)
    bits=(values & 1).astype(np.uint8)
    balance=float(bits.mean()) if bits.size else 0.0
    p=np.bincount(bits,minlength=2).astype(np.float64)/max(bits.size,1)
    entropy=float(-(p[p>0]*np.log2(p[p>0])).sum())
    # Sequential PoV test: values 2k and 2k+1 tend toward equal frequencies under LSB replacement.
    hist=np.bincount(values,minlength=256).astype(np.float64)
    pair=hist[0::2]+hist[1::2]
    expected=pair/2
    valid=expected>0
    chi=float((((hist[0::2][valid]-expected[valid])**2+(hist[1::2][valid]-expected[valid])**2)/expected[valid]).sum())
    dof=max(int(valid.sum()),1)
    pvalue=_gamma_q(dof/2,chi/2)
    shaped=rgb.astype(np.uint8)&1
    horiz=shaped[:,:-1,:] != shaped[:,1:,:] if shaped.shape[1]>1 else np.zeros((shaped.shape[0],0,3),bool)
    vertical=shaped[:-1,:,:] != shaped[1:,:,:] if shaped.shape[0]>1 else np.zeros((0,shaped.shape[1],3),bool)
    transition=float(np.concatenate((horiz.ravel(),vertical.ravel())).mean()) if horiz.size+vertical.size else 0.0
    upper=(rgb.astype(np.uint8)>>1)&1
    upper_h=upper[:,:-1,:] != upper[:,1:,:] if upper.shape[1]>1 else np.zeros((upper.shape[0],0,3),bool)
    upper_v=upper[:-1,:,:] != upper[1:,:,:] if upper.shape[0]>1 else np.zeros((0,upper.shape[1],3),bool)
    upper_transition=float(np.concatenate((upper_h.ravel(),upper_v.ravel())).mean()) if upper_h.size+upper_v.size else 0.0
    def neighbor_correlation(plane: np.ndarray) -> float:
        pairs=[]
        for left,right in ((plane[:,:-1,:],plane[:,1:,:]),(plane[:-1,:,:],plane[1:,:,:])):
            if left.size:
                a=left.ravel(); b=right.ravel(); stride=max(1,a.size//500000)
                pairs.append((a[::stride].astype(np.float64),b[::stride].astype(np.float64)))
        if not pairs:return 0.0
        a=np.concatenate([v[0] for v in pairs]); b=np.concatenate([v[1] for v in pairs])
        if a.std()==0 or b.std()==0:return 0.0
        return float(np.mean((a-a.mean())*(b-b.mean()))/(a.std()*b.std()))
    lsb_corr=neighbor_correlation(shaped); upper_corr=neighbor_correlation(upper)
    # Score component captures randomness-like statistics; format policy excludes JPEG from assessment.
    balance_random=max(0.0,1-abs(balance-.5)/.10)
    entropy_random=max(0.0,min(1.0,(entropy-.80)/.20))
    transition_random=max(0.0,min(1.0,(transition-.25)/.25))
    # A non-small goodness-of-fit p-value means pair equality cannot be rejected;
    # this is compatible with replacement, though natural content can also fit.
    pair_equalized=max(0.0,min(1.0,(pvalue-.05)/.45))
    score=(balance_random+entropy_random+transition_random+pair_equalized)/4
    return {"sampled_channel_values":int(bits.size),"lsb_one_ratio":round(balance,6),"lsb_bit_balance_deviation_from_half":round(abs(balance-.5),6),
            "lsb_plane_shannon_entropy_bits":round(entropy,6),"lsb_spatial_transition_rate":round(transition,6),
            "lsb_neighbor_correlation":round(lsb_corr,6),"upper_bit_plane_transition_rate":round(upper_transition,6),
            "upper_bit_neighbor_correlation":round(upper_corr,6),"pair_of_values_chi_square":round(chi,6),
            "pair_of_values_degrees_of_freedom":dof,"pair_of_values_p_value":round(pvalue,8),
            "pair_equalization_indicator_score":round(pair_equalized,4),
            "pair_equalization_interpretation":"high p-value means pair frequencies are compatible with LSB replacement equalization; not proof of embedding",
            "random_like_indicator_components":{"bit_balance":round(balance_random,4),"lsb_entropy":round(entropy_random,4),"spatial_transitions":round(transition_random,4),"pair_equalization":round(pair_equalized,4)},
            "indicator_score":round(score,4),"interpretation_status":"limited_by_lossy_compression" if lossy else "evaluated_lossless_spatial_samples"}


def analyze_steganography(*, investigation_id: str, path: Path) -> SteganalysisResponse:
    started=time.perf_counter()
    try:
        data=path.read_bytes()
        with Image.open(path) as image:
            fmt=image.format
            if fmt not in {"PNG","JPEG","WEBP"}: raise SteganalysisError("The stored image format is unsupported for steganalysis.")
            image.load(); rgb=np.asarray(image.convert("RGB"),dtype=np.uint8)
            webp_lossless=fmt=="WEBP" and _webp_is_lossless(data)
    except (UnidentifiedImageError,OSError,ValueError) as exc:
        raise SteganalysisError("The stored original could not be decoded for steganalysis.") from exc
    try:
        lossy=fmt=="JPEG" or (fmt=="WEBP" and not webp_lossless)
        structure=_structure(path,data,fmt)
        lsb=_lsb_statistics(rgb,lossy)
        structural_flags=[]
        if structure.get("trailing_bytes",0)>0: structural_flags.append("trailing_data_after_format_end")
        if structure.get("unknown_critical_chunks"): structural_flags.append("unknown_critical_chunks")
        if structure.get("unknown_chunks"): structural_flags.append("non_standard_png_chunks")
        if structure.get("large_metadata_chunks"): structural_flags.append("unusually_large_metadata_chunks")
        if structure.get("chunk_crc_errors"): structural_flags.append("png_chunk_crc_mismatch")
        if structure.get("malformed_container"): structural_flags.append("malformed_or_incomplete_container")
        structure["structural_flags"]=structural_flags
        lsb_score=0 if lossy else lsb["indicator_score"]
        # Structural extras raise review signal; score remains a transparent heuristic aggregation.
        structural_score=min(1.0,0.75 if structure["trailing_bytes"] else 0.2*len(structural_flags))
        structure["structural_indicator_score"]=round(structural_score,4)
        composite=round(max(lsb_score,structural_score),4)
        if lossy and not structural_flags: assessment="inconclusive"
        elif composite>=0.55: assessment="elevated_stego_indicators"
        elif lossy: assessment="inconclusive"
        else: assessment="no_strong_stego_indicators"
        findings=[f"Container inspection found {structure['trailing_bytes']} bytes after the recognized {structure['eof_marker']} boundary." if structure["eof_marker_found"] else "A valid format end marker or container boundary could not be confirmed.",
                  f"Spatial LSB bit balance was {lsb['lsb_one_ratio']:.3f}, entropy {lsb['lsb_plane_shannon_entropy_bits']:.3f} bits, transition rate {lsb['lsb_spatial_transition_rate']:.3f}; pair-of-values chi-square p-value was {lsb['pair_of_values_p_value']:.4g}."]
        if lossy: findings.append("Spatial LSB indicators were computed for transparency but excluded from assessment because lossy compression disrupts decoded spatial LSB relationships.")
        if structural_flags: findings.append("Structural review flags: " + ", ".join(structural_flags) + ".")
        limitations=["Statistical anomalies are indicators only; they do not prove covert communication or identify/decode a payload.",
                    "Natural image content can produce random-like LSB statistics, and low-rate, adaptive, encrypted, or well-designed payloads may evade these tests.",
                    "Spatial LSB tests are meaningful primarily for lossless formats; JPEG and lossy WebP compression changes spatial samples and limits interpretation.",
                    "Trailing bytes or unusual chunks can have benign application-specific explanations and require manual contextual review."]
        return SteganalysisResponse(investigation_id=investigation_id,analysis_type=ANALYSIS_TYPE,assessment=assessment,
            composite_indicator_score=composite,structural_metrics=structure,lsb_statistics=lsb,
            format_context={"source_format":fmt,"lossy_compression":lossy,"webp_lossless_chunk_detected":webp_lossless if fmt=="WEBP" else None,
                            "spatial_lsb_status":"limited_by_lossy_compression" if lossy else "applicable_with_caveats",
                            "spatial_lsb_score_included":not lossy},findings=findings,limitations=limitations,method_version=METHOD_VERSION,
            analysis_timestamp=datetime.now(timezone.utc),duration_ms=round((time.perf_counter()-started)*1000,1),status="completed")
    except SteganalysisError: raise
    except Exception as exc: raise SteganalysisError("Steganalysis could not be completed for this image.") from exc
