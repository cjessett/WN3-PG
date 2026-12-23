import unittest
import numpy as np
from numcodecs import Blosc
from wn3pg.wn2_range import scalar


class RangeTests(unittest.TestCase):
    def test_block(self):
        x=np.arange(300013,dtype='<f4')
        for name in ('lz4','zstd'):
            codec=Blosc(cname=name,blocksize=65536)
            data=codec.encode(x)
            meta=dict(dtype=x.dtype.str,order='C',compressor=codec.get_config(),chunks=x.shape)
            for i in (0,130500,len(x)-1):
                value,size=scalar(lambda a,n:data[a:a+n],meta,i)
                self.assertEqual(value,x[i])
                self.assertEqual(size,len(data))
