"""Windows 单核测试仅限制当前线程。在多处理器组或同构 CPU 上保留系统调度。"""
import ctypes as ct
import struct


class GroupAffinity(ct.Structure):
    _fields_ = [('mask', ct.c_size_t), ('group', ct.c_ushort), ('reserved', ct.c_ushort * 3)]


def _apply_mask(mask):
    fn = ct.windll.kernel32.SetThreadAffinityMask
    fn.argtypes = [ct.c_void_p, ct.c_size_t]
    fn.restype = ct.c_size_t
    old = fn(ct.c_void_p(-2), mask)  # GetCurrentThread 伪句柄，指针宽度
    if not old:
        raise ct.WinError()
    return old


def _indices(mask):
    return [i for i in range(mask.bit_length()) if mask & (1 << i)]


def pin(status):
    kernel = ct.windll.kernel32
    affinity = GroupAffinity()
    if kernel.GetActiveProcessorGroupCount() != 1 or not kernel.GetThreadGroupAffinity(
            ct.c_void_p(-2), ct.byref(affinity)):
        status['reason'] = 'Windows CPU group'
        return None
    size = ct.c_ulong()
    query = kernel.GetSystemCpuSetInformation
    query(None, 0, ct.byref(size), None, 0)
    data = ct.create_string_buffer(size.value)
    if not query(data, len(data), ct.byref(size), None, 0):
        raise ct.WinError()
    classes = {}
    offset = 0
    while offset < size.value:
        length, kind = struct.unpack_from('<II', data, offset)
        if length < 20 or offset + length > size.value:
            raise ValueError('CPU set')
        if kind == 0:
            group, index, efficiency = struct.unpack_from('<HB3xB', data, offset + 12)
            if group == affinity.group and affinity.mask & (1 << index):
                classes[index] = efficiency
        offset += length
    status['before'] = _indices(affinity.mask)
    if len(set(classes.values())) <= 1:
        status['reason'] = 'Windows CPU class'
        return None
    fastest = max(classes.values())
    cpus = [i for i, perf in classes.items() if perf == fastest]
    old = _apply_mask(sum(1 << i for i in cpus))
    status.update(pinned=True, actual=sorted(cpus))
    return old


def restore(mask, status):
    _apply_mask(mask)
    status['restored'] = _indices(mask)
