from os import listdir
from os.path import exists, getmtime, getsize, isdir, join, normpath
from re import sub

from enigma import ePixmap, eServiceCenter, eServiceReference, iServiceInformation

import NavigationInstance
from ServiceReference import ServiceReference

from Components.config import config, ConfigText, ConfigYesNo
from Components.Harddisk import harddiskmanager
from Components.Renderer.Renderer import Renderer
from Tools.Alternatives import GetWithAlternative
from Tools.Directories import SCOPE_GUISKIN, SCOPE_SKINS, resolveFilename, sanitizeFilename

config.misc.picon_path = ConfigText(default = "/usr/share/enigma2/picon/")
config.misc.picon_search_hdd = ConfigYesNo (default = False)

searchPaths = []
lastPiconPath = None  # default/infobar path as plain string for plugins
piconPathCache = {}


def resetPiconPath():
	global lastPiconPath, piconPathCache
	lastPiconPath = None
	piconPathCache = {}


def setPiconPath(key=None, path=None):
    global lastPiconPath, piconPathCache  # OpenSPA [norhap] piconPathCache necessary for PiconPatch.
    if path is None:  # OpenSPA [norhap] Legacy call for PiconPaths.py.
        lastPiconPath = None
        piconPathCache = {}
        initPiconPaths()
        return
    piconPathCache[key] = path
    if key in (None, "infobar"):
        lastPiconPath = path


def getDefaultPiconPath():
	path = getPiconPath("infobar") or lastPiconPath or next((x for x in searchPaths if not x.startswith("/media/net")), None)
	return normpath(path) if path else None


def getPiconPath(mode=None):
	try:
		if not config.picon.mode.value:
			return None
		if mode not in ("channelselection", "infobar", "openwebif"):
			mode = "infobar"
		modeValue = getattr(config.picon, mode).value
		path = getattr(config.picon, f"set{modeValue}").path.value
	except AttributeError:
		return None
	return path if isdir(path) else None


def initPiconPaths():
	global searchPaths
	searchPaths = []
	######## OPENSPA [morser] Add picon path in config ######################
	path = str(config.misc.picon_path.value)
	for mp in ("/usr/share/enigma2/", "/", path):
		onMountpointAdded(mp)
	for part in harddiskmanager.getMountedPartitions():
		if not part.mountpoint.startswith("/media/hdd") or config.misc.picon_search_hdd.value:
			onMountpointAdded(part.mountpoint)

def onMountpointAdded(mountpoint):
	global searchPaths
	######## OPENSPA [morser] Add others folders ######################
	try:
		path = join(mountpoint, 'XPicons', "")
		if isdir(path) and path not in searchPaths:
			for fn in listdir(path):
				if fn.endswith(".png"):
					print("[Picon] adding path:", path)
					searchPaths.append(path)
					break
		path = join(mountpoint, "picon/XPicons", "")
		if isdir(path) and path not in searchPaths:
			for fn in listdir(path):
				if fn.endswith(".png"):
					print("[Picon] adding path:", path)
					searchPaths.append(path)
					break
		path = join(mountpoint, "XPicons/picon", "")
		if isdir(path) and path not in searchPaths:
			for fn in listdir(path):
				if fn.endswith(".png"):
					print("[Picon] adding path:", path)
					searchPaths.append(path)
					break
		path = join(mountpoint, "picon", "")
		if isdir(path) and path not in searchPaths:
			for fn in listdir(path):
				if fn.endswith(".png"):
					print(f"[Picon] adding path: {path}")
					searchPaths.append(path)
					break
		path = mountpoint
		if isdir(path) and path not in searchPaths:
			for fn in listdir(path):
				if fn.endswith(".png"):
					print("[Picon] adding path:", path)
					searchPaths.append(path)
					break
	except Exception as err:
		print(f"[Picon] Failed to investigate {mountpoint}:{str(err)}")
	#################################################################################

def onMountpointRemoved(mountpoint):
	global searchPaths
	######## OPENSPA [morser] Delete All folders in mountpoint ######################
	for x in searchPaths:
		path = mountpoint
		if mountpoint in x:
			try:
				searchPaths.remove(x)
				print(f"[Picon] removed path: {path}")
			except Exception:
				pass
	#################################################################################

def onPartitionChange(why, part):
	match why:
		case "add":
			onMountpointAdded(part.mountpoint)
		case "remove":
			onMountpointRemoved(part.mountpoint)


def findPicon(serviceName, mode=None):
	try:
		key = mode if config.picon.mode.value else None
	except AttributeError:
		key = None  # Use the single-path cache when the Picon configuration is incomplete.
	cachedPath = piconPathCache.get(key)
	if cachedPath is not None:
		pngname = join(cachedPath, f"{serviceName}.png")
		return pngname if exists(pngname) else ""
	else:
		path = getPiconPath(mode)
		if path:
			setPiconPath(key, path)
			pngname = join(path, f"{serviceName}.png")
			return pngname if exists(pngname) else ""
		for path in searchPaths:
			if isdir(path) and not path.startswith("/media/net"):
				pngname = join(path, f"{serviceName}.png")
				if exists(pngname):
					setPiconPath(key, path)
					return pngname
		return ""


def getChannelSelectionPiconName(serviceName):
	return getDABCachedImage(serviceName) or getPiconName(serviceName, mode="channelselection")


def getOpenWebifPiconName(serviceName):
	return getPiconName(serviceName, mode="openwebif")


def getPiconName(serviceName, mode=None):
	fields = GetWithAlternative(serviceName).split(":", 10)[:10]  # Remove the path and name fields, and replace ":" by "_"
	if not fields or len(fields) < 10:
		return ""
	pngname = findPicon("_".join(fields), mode)
	if not pngname and not fields[6].endswith("0000"):
		fields[6] = fields[6][:-4] + "0000"  # Remove "sub-network" from namespace
		pngname = findPicon("_".join(fields), mode)
	if not pngname and fields[0] != "1":
		fields[0] = "1"  # Fallback to 1 for other reftypes
		pngname = findPicon("_".join(fields), mode)
	if not pngname and fields[2] != "1":
		fields[2] = "1"  # Fallback to 1 for services with different service types
		pngname = findPicon("_".join(fields), mode)
	if not pngname:
		if (sName := ServiceReference(serviceName).getServiceName().replace('\x80', '').replace('\x86', '').replace('\x87', '')) and "SID 0x" not in sName and (utf8Name := sanitizeFilename(sName).lower()) and utf8Name != "__":  # avoid lookups on zero length service names
			legacyName = sub("[^a-z0-9]", "", utf8Name.replace("&", "and").replace("+", "plus").replace("*", "star").replace(_("(TV)"), "").replace(_("(Radio)"), "").replace("remote", "").lower())  # legacy ascii service name picons
			pngname = findPicon(utf8Name, mode) or legacyName and findPicon(legacyName, mode) or findPicon(sub(r"(fhd|uhd|hd|sd|4k)$", "", utf8Name).strip(), mode) or legacyName and findPicon(sub(r"(fhd|uhd|hd|sd|4k)$", "", legacyName).strip(), mode)
	return pngname


def getDABCachedImage(serviceName):
	ref = eServiceReference(serviceName or "")
	if ref.type != eServiceReference.idServiceDAB:
		return ""
	info = eServiceCenter.getInstance().info(ref)
	image = info and info.getInfoString(ref, iServiceInformation.sTagImage) or ""
	return image if image and exists(image) else ""


def getDABImage(serviceName):
	ref = eServiceReference(serviceName or "")
	if ref.type != eServiceReference.idServiceDAB or NavigationInstance.instance is None:
		return ""
	playingRef = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
	if not playingRef or playingRef.toString().split(":", 10)[:10] != ref.toString().split(":", 10)[:10]:
		return ""
	service = NavigationInstance.instance.getCurrentService()
	info = service and service.info()
	image = info and info.getInfoString(iServiceInformation.sTagImage) or ""
	return image if image and exists(image) else ""


class Picon(Renderer):
	GUI_WIDGET = ePixmap

	def __init__(self):
		Renderer.__init__(self)
		self.piconsize = (0, 0)
		self.pngname = ""
		self.lastPath = None
		self.mode = None
		self.setDefaultPicon()

	def applySkin(self, desktop, parent):
		attribs = self.skinAttributes[:]
		for (attrib, value) in self.skinAttributes:
			match attrib:
				case "mode":
					if value in ("infobar", "channelselection"):
						self.mode = value
						self.setDefaultPicon(value)
					attribs.remove((attrib, value))
				case "path":
					self.addPath(value)
					attribs.remove((attrib, value))
				case "size":
					self.piconsize = value
		self.skinAttributes = attribs
		return Renderer.applySkin(self, desktop, parent)

	def postWidgetCreate(self, instance):
		self.changed((self.CHANGED_DEFAULT,))

	def changed(self, what):
		self.updateAnimationPolicy()
		if self.instance:
			pngname = ""
			match what[0]:
				case 1 | 3:
					pngname = getDABImage(self.source.text) or getDABCachedImage(self.source.text) or getPiconName(self.source.text, self.mode)
					if not exists(pngname):  # No picon for service found
						pngname = self.defaultpngname
					if not config.usage.showpicon.value:
						pngname = self.nopicon
					pngkey = (pngname, getmtime(pngname), getsize(pngname)) if pngname and exists(pngname) else pngname
					if self.pngname != pngkey:
						if pngname:
							self.instance.setScale(1)
							self.instance.setPixmapFromFile(pngname)
							self.instance.show()
						else:
							self.instance.hide()
						self.pngname = pngkey
				case 2:
					self.pngname = ""
					self.instance.hide()

	def setDefaultPicon(self, mode=None):
		defaultName = "picon_default"
		pngname = findPicon(defaultName)  # No mode on purpose, the default picon always comes from the infobar path.
		self.defaultpngname = None
		if not pngname:
			tmp = resolveFilename(SCOPE_GUISKIN, f"{defaultName}.png")
			if exists(tmp):
				pngname = tmp
			else:
				pngname = resolveFilename(SCOPE_SKINS, f"skin_default/{defaultName}.png")
		self.nopicon = resolveFilename(SCOPE_SKINS, f"skin_default/{defaultName}.png")
		if getsize(pngname):
			self.defaultpngname = pngname
			self.nopicon = pngname

	def addPath(self, value):
		if exists(value):
			global searchPaths
			value = join(value, "")
			if value not in searchPaths:
				searchPaths.append(value)

###OPENSPA [morser] for Picon Path change
# OpenSPA [norhap] This has been redefined in the code with the latest changes; there are two definitions.
# def setPiconPath():
# 	global lastPiconPath
# 	lastPiconPath = {}
# 	initPiconPaths()
#####################################

harddiskmanager.on_partition_list_change.append(onPartitionChange)
initPiconPaths()
