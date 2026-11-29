function openTab(tabId, contentId) {
  var i, tabcontent, tablinks;
  tabcontent = document.getElementsByClassName("tab-content");
  for (i = 0; i < tabcontent.length; i++) {
    tabcontent[i].style.bottom = "-100%";
    tabcontent[i].style.zIndex = "0";
  }
  tablinks = document.getElementsByClassName("tab");
  for (i = 0; i < tablinks.length; i++) {
    tablinks[i].classList.remove("active");
  }
  document.getElementById(contentId).style.bottom = "0%";
  document.getElementById(contentId).style.zIndex = "1";
  document.getElementById(tabId).classList.add("active");
}