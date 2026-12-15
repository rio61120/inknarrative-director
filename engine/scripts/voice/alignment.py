"""Validate externally supplied alignment; Gemini TTS supplies no word timestamps."""
from .common import fail, number


def measured_alignment(block,duration):
    alignment=block.get('alignment')
    if not alignment:
        return [],[],'estimated'
    if (alignment.get('verified') is not True or not alignment.get('method') or
            alignment.get('audio_sha256')!=block.get('sha256')):
        fail('ALIGNMENT_FAILED','External alignment must identify method, verified status and matching audio hash')
    chars=alignment.get('characters',[]); words=alignment.get('words',[])
    for rows in (chars,words):
        if not isinstance(rows,list): fail('ALIGNMENT_FAILED','Alignment rows must be arrays')
        previous=0
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get('text'),str):
                fail('ALIGNMENT_FAILED','Invalid alignment row')
            start=number(row.get('start'),'alignment.start',0,duration)
            end=number(row.get('end'),'alignment.end',start,duration)
            if start<previous:
                fail('ALIGNMENT_FAILED','Alignment is not monotonic')
            previous=end
    return chars,words,'verified-external'
