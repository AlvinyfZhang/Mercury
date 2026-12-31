#include "Gesture.h"
#include <Carbon/Carbon.h>
#include <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <math.h>
#include <pthread.h>
#include <stddef.h>
#include <string.h>

// Private macOS multitouch ABI. Only coordinates during one tap are kept in RAM.
typedef struct {
 int32_t frame,padding; double time; int32_t id,state,kind,hand;
 float x,y,rest[14];
} Contact;
_Static_assert(sizeof(Contact)==96 && offsetof(Contact,x)==32,"Unexpected touch layout");
typedef struct {
 int busy,bad,four,n;
 double start,last,deadline;
 int ids[4]; float x[4],y[4];
} Tap;
static int update(Tap *s,Contact *a,int n,double now){
 if(s->busy && (now<s->last || now-s->last>0.45))s->busy=0;
 int count=0;
 for(int i=0;i<n;i++)if(a[i].state>=3&&a[i].state<=5)count++;
 if(!count){
   int fire=s->busy && s->four && !s->bad && now-s->start>=0.025 && now-s->start<0.36;
   double until=fire?now+0.85:s->deadline;
   memset(s,0,sizeof(*s));s->deadline=until;return fire;
 }
 if(!s->busy){
   s->start=now; s->busy=1;s->n=0;s->four=0;s->bad=now<s->deadline;
 }
 s->last=now;
 if(count>4 || now-s->start>0.36)s->bad=1;
 for(int i=0;i<n && !s->bad;i++){
   Contact c=a[i]; if(c.state<3||c.state>5)continue;
   if(!isfinite(c.x)||!isfinite(c.y)||c.x<0||c.x>1||c.y<0||c.y>1){s->bad=1;break;}
   int j=0; while(j<s->n && s->ids[j]!=c.id)j++;
   if(j==s->n){
     if(j==4 || now-s->start>0.145){s->bad=1;break;}
     s->ids[j]=c.id;s->x[j]=c.x;s->y[j]=c.y;s->n++;
   }
   if(hypotf(c.x-s->x[j],c.y-s->y[j])>0.048)s->bad=1;
 }
 if(count==4 && s->n==4)s->four=1;
 return 0;
}
int testGesture(void){
 Contact v[5]={0};for(int i=0;i<5;i++){v[i].id=i+1;v[i].state=4;v[i].x=0.1*i;v[i].y=0.4;}
 Tap t={0};
 update(&t,v,2,1);update(&t,v,4,1.055);update(&t,v,2,1.10);
 if(!update(&t,v,0,1.14))return 1;
 update(&t,v,4,1.25);if(update(&t,v,0,1.33))return 2;
 update(&t,v,4,3);v[1].x+=.2;update(&t,v,4,3.05);if(update(&t,v,0,3.1))return 3;
 update(&t,v,3,5);if(update(&t,v,0,5.1))return 4;
 update(&t,v,5,7);if(update(&t,v,0,7.13))return 5;
 update(&t,v,4,9);if(update(&t,v,0,9.42))return 6;
 return 0;
}
static void (*trigger)(void),(*keyAction)(void);
static CFArrayRef devices;
static Tap state[8];
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;
static int frame(void* dev,Contact *data,int count,double timestamp,int index){
 if(count<0 || count>16 || (count&&!data) || !devices)return 0;
 int fire=0;
 pthread_mutex_lock(&mutex);
 for(int i=0;i<CFArrayGetCount(devices)&&i<8;i++){
    if(CFArrayGetValueAtIndex(devices,i)==dev){
       fire=update(state+i,data,count,CFAbsoluteTimeGetCurrent()); break;
    }
 }
 pthread_mutex_unlock(&mutex);
 if(fire && trigger)trigger();
 return 0;
}
int startTrackpad(void (*callback)(void)){
 void *lib=dlopen("/System/Library/PrivateFrameworks/MultitouchSupport.framework/MultitouchSupport",RTLD_LOCAL|RTLD_LAZY);
 if(!lib)return -1;
 CFArrayRef (*list)(void)=dlsym(lib,"MTDeviceCreateList");
 void (*reg)(void*,typeof(frame)*)=dlsym(lib,"MTRegisterContactFrameCallback");
 int (*start)(void*,int)=dlsym(lib,"MTDeviceStart");
 if(!reg||!list||!start)return -2;
 devices=list();trigger=callback;
 if(!devices)return 0;
 int active=0;
 for(int i=0;i<CFArrayGetCount(devices)&&i<8;i++){
    void* dev=(void*)CFArrayGetValueAtIndex(devices,i);
    reg(dev,frame);
    if(start(dev,0)==0)active++;
 }
 return active;
}
static OSStatus hot(EventHandlerCallRef ref,EventRef event,void* data){
 if(keyAction)keyAction(); return noErr;
}
int startShortcut(void (*callback)(void)){
 keyAction=callback;
 EventTypeSpec event={kEventClassKeyboard,kEventHotKeyPressed};
 EventHotKeyID id={0x57524346,1};EventHotKeyRef ref;
 OSStatus result=InstallApplicationEventHandler(hot,1,&event,NULL,NULL);
 if(result)return result;
 return RegisterEventHotKey(kVK_ANSI_G,cmdKey+shiftKey+optionKey,id,GetApplicationEventTarget(),0,&ref);
}
