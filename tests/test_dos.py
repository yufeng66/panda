#!/usr/bin/env python3
# host side support for the comma three's internal panda: STM32F4, on USB, maybe with an old bootstub
import os
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

from panda import Panda, PandaDFU, McuType

SERIAL = "010002000300040005000600"
OLD_BOOTSTUB_RESPONSE = b"\xff\x00\xc1\x3e\xde\xad\xd0\x0d" + bytes(56)


class TestMcuSelection(unittest.TestCase):
  def _panda(self, hw_type):
    p = Panda.__new__(Panda)
    p._handle = Mock()
    p._handle.controlRead.return_value = hw_type
    p._serial = SERIAL
    p.bootstub = True
    return p

  def test_mcu_type(self):
    for hw_type, mcu, internal in ((b"\x06", McuType.F4, True), (b"\x07", McuType.H7, False), (b"\x09", McuType.H7, True),
                                   (b"\x0a", McuType.H7, True), (b"\xb1", McuType.H7, False)):
      with self.subTest(hw_type=hw_type):
        p = self._panda(hw_type)
        self.assertEqual(p.get_mcu_type(), mcu)
        self.assertEqual(p.is_internal(), internal)

  def test_unknown_type_has_no_firmware(self):
    for hw_type in (b"\x00", b"\x03", b"\xff", b""):
      with self.subTest(hw_type=hw_type), self.assertRaisesRegex(ValueError, "Unknown HW"):
        self._panda(hw_type).get_mcu_type()

  def test_dfu_serial(self):
    self.assertEqual(self._panda(b"\x06").get_dfu_serial(), "000800100004")
    self.assertEqual(self._panda(b"\x09").get_dfu_serial(), "000800060004")
    self.assertIsNone(PandaDFU.st_serial_to_dfu_serial(None, McuType.F4))

  def test_flash_uses_the_image_of_the_mcu(self):
    with tempfile.TemporaryDirectory() as d, patch("panda.python.FW_PATH", d):
      for hw_type, mcu in ((b"\x06", McuType.F4), (b"\x09", McuType.H7)):
        with self.subTest(hw_type=hw_type):
          image = mcu.name.encode() * 100
          with open(os.path.join(d, mcu.config.app_fn), "wb") as f:
            f.write(image)
          p = self._panda(hw_type)
          with patch.object(p, "get_signature", return_value=b"old"), patch.object(p, "get_version", return_value=""), \
               patch.object(p, "reconnect"), patch.object(Panda, "flash_static") as flash_static:
            self.assertFalse(p.up_to_date())
            p.flash()
            flash_static.assert_called_once_with(p._handle, image, mcu_type=mcu)
          with patch.object(p, "get_signature", return_value=image[-128:]):
            self.assertTrue(p.up_to_date())

  def test_flash_sectors(self):
    # sector 0 is the bootstub, and too large images are refused before anything is erased
    for size, last_sector in ((63816, 4), (0x4000 * 3 + 0x10000 + 0x20000 * 3, None)):
      handle = Mock()
      with patch.object(Panda, "flasher_present", return_value=True):
        if last_sector is None:
          self.assertRaises(AssertionError, Panda.flash_static, handle, bytes(size), McuType.F4)
          handle.controlWrite.assert_not_called()
          handle.bulkWrite.assert_not_called()
        else:
          Panda.flash_static(handle, bytes(size), McuType.F4)
          erased = [c.args[2] for c in handle.controlWrite.call_args_list if c.args[1] == 0xb2]
          self.assertEqual(erased, list(range(1, last_sector + 1)))
          self.assertEqual(sum(len(c.args[1]) for c in handle.bulkWrite.call_args_list), 0x4000 * 3 + 0x10000)


class TestOldBootstub(unittest.TestCase):
  def _connect(self, response, bcd, pid=0xddee):
    device = Mock()
    device.getVendorID.return_value = 0x3801
    device.getProductID.return_value = pid
    device.getSerialNumber.return_value = SERIAL
    device.getbcdDevice.return_value = bcd

    def control_read(_type, request, *_args):
      return {0xc1: response, 0xdd: struct.pack("<II", Panda.HEALTH_PACKET_VERSION, Panda.CAN_PACKET_VERSION)}.get(request, b"")
    device.open.return_value.controlRead.side_effect = control_read

    context = Mock()
    context.getDeviceList.return_value = [device]
    with patch("panda.python.usb1.USBContext", return_value=context):
      return Panda(SERIAL, disable_checks=False)

  def test_type_from_descriptor(self):
    p = self._connect(OLD_BOOTSTUB_RESPONSE, 0x0600)
    self.assertTrue(p.bootstub)
    self.assertEqual(p.get_type(), Panda.HW_TYPE_DOS)
    self.assertEqual(p.get_mcu_type(), McuType.F4)

  def test_never_guess(self):
    # not a supported type in the descriptor
    for bcd in (None, -1, 0x10000, 0x2300, 0, 0x0300):
      with self.subTest(bcd=bcd):
        self.assertRaises(ValueError, self._connect(OLD_BOOTSTUB_RESPONSE, bcd).get_mcu_type)
    # a real response always wins
    self.assertEqual(self._connect(b"\x09", 0x0600).get_type(), b"\x09")
    # only in the bootstub
    self.assertEqual(self._connect(OLD_BOOTSTUB_RESPONSE, 0x0600, pid=0xddcc).get_type(), OLD_BOOTSTUB_RESPONSE)


if __name__ == "__main__":
  unittest.main()
