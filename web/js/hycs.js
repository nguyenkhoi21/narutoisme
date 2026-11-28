function addToFavorite()
{
	var title = document.title;
    if(window.sidebar)
    {
        window.sidebar.addPanel(title,url,"");
    }
    else if(document.all)
    {
        window.external.AddFavorite(url,title);
    }
    else
    {
        return true;
    }
}

function gotoHomePage()
{
	window.open(homepage, '_blank')
}
	
function requestSupport()
{
	window.open(support, '_blank')
}

function gotoForum()
{
	window.open(forum, '_blank')
}

function getNewbieCard()
{
	window.open(newbieCard, '_blank')
}

function gotoChargePage()
{
	window.open(charge, '_blank')
}

function onDisconnectedHandle() 
{
	window.open(homepage, '_self')
}

function getUrlParams()
{
    var strHref =document.location.href;
    var intPos = strHref.indexOf("?");
    var strRight=strHref.substr(intPos+1);
    var arrtmp = strRight.split("&");
    var len = arrtmp.length;
    var params = new Object();
    for(var i=0;i<len;i++)
    {
        var arr=arrtmp[i].split("=");
        params[arr[0]] = arr[1];
    }

    return params;
}

function getLoginParams()
{
    var source = getCookie("UQEE_COOKIE_SOURCE");
    var platform = getCookie("UQEE_COOKIE_PLATFORM");
    var loginname = getCookie("UQEE_COOKIE_LOGINNAME");
    var serverid = getCookie("UQEE_COOKIE_SERVERID");
    var fcm = getCookie("UQEE_COOKIE_FCM");
    var timestamp = getCookie("UQEE_COOKIE_TIMESTAMP");
    var logserv = getCookie("LogService");
    var refreshkey = getCookie("RefreshKey");
    
    var params = new Object();
    if(source) params["source"] = source;
    if(platform) params["platform"] = platform;
    if(loginname) params["loginname"] = loginname;
    if(serverid) params["serverid"] = serverid;
    if(fcm) params["fcm"] = fcm;
    if(logserv) params["logserv"] = logserv;
    if(refreshkey) params["refreshkey"] = refreshkey;
    if(timestamp) params["timestamp"] = timestamp;
    
    return params;
} 

function getCookie(Name) 
{ 
    var search = Name + "=" 
    if(document.cookie.length > 0) 
    { 
        offset = document.cookie.indexOf(search) 
        if(offset != -1) 
        { 
            offset += search.length 
            end = document.cookie.indexOf(";", offset) 
            if(end == -1) end = document.cookie.length 
            return unescape(document.cookie.substring(offset, end)) 
        } 
        else return null; 
    } 
} 
