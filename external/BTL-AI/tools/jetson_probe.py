"""Standalone stdlib preflight; usable before installing laptop dependencies."""
import glob,json,os,platform,sys

def probe():
    l4t='/etc/nv_tegra_release';model='/proc/device-tree/model'
    def read(path):
        try:
            with open(path) as f:return f.read().strip('\x00\n')
        except OSError:return None
    return dict(machine=platform.machine(),python=sys.version,python_compatible=sys.version_info>=(3,11),
        device_model=read(model),l4t=read(l4t),camera_nodes=glob.glob('/dev/video*'),
        status='PREFLIGHT_ONLY; NO_CAMERA_OPENED; NO_SPI_OR_MOTOR',
        required_next=['Confirm Jetson model/RAM/JetPack','Probe installed OpenCV DNN and FFmpeg on device',
                       'Benchmark actual source/read age and end-to-end pipeline','Supply teacher SPI protocol and pin mapping'])
if __name__=='__main__':print(json.dumps(probe(),indent=2))
