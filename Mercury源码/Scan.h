// C API subset of Tesseract 5 (Apache-2.0), linked statically.
typedef struct TessBaseAPI TessBaseAPI;
TessBaseAPI *TessBaseAPICreate(void);
void TessBaseAPIDelete(TessBaseAPI *);
int TessBaseAPIInit3(TessBaseAPI *, const char *, const char *);
void TessBaseAPISetPageSegMode(TessBaseAPI *, int);
void TessBaseAPISetImage(TessBaseAPI *, const unsigned char *, int, int, int, int);
void TessBaseAPISetSourceResolution(TessBaseAPI *, int);
char *TessBaseAPIGetUTF8Text(TessBaseAPI *);
int TessBaseAPIMeanTextConf(TessBaseAPI *);
void TessDeleteText(const char *);
int setMsgSeverity(int);
char *TessBaseAPIGetTsvText(TessBaseAPI *, int);
