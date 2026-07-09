from __future__ import absolute_import

import maya.OpenMayaUI as omui
import shiboken2
from PySide2 import QtWidgets


def get_maya_window():
    main_window_ptr = omui.MQtUtil.mainWindow()
    try:
        return shiboken2.wrapInstance(long(main_window_ptr), QtWidgets.QWidget)
    except NameError:
        return shiboken2.wrapInstance(int(main_window_ptr), QtWidgets.QWidget)
