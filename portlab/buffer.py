def check_buffer(linux,qnx):
    """Check both the return length and every byte, including the untouched guard."""
    expected=[]
    for f,value in enumerate((b"AX:17",b"0017")):
        for cap in (0,4,12):
            buf=bytearray(b"~"*16)
            if cap:
                part=value[:cap-1]+b"\0"
                buf[:len(part)]=part
            expected.append(f"{f} {cap} {len(value)} {buf.hex()}")
    for folder in (linux,qnx):
        if (folder/"buffer.stdout").read_text().splitlines()!=expected:
            raise ValueError("REVIEW: bounded-format output, return length or untouched bytes changed")
    return {"%s:%u":"%s:%u","%04u":"%04u"}
